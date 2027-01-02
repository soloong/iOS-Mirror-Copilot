"""Single-client HTTP/CONNECT and SOCKS5 TCP shaper. No traffic logs."""
import asyncio as aio
import ipaddress
import socket
import time
import threading
import secrets
from urllib.parse import urlsplit


class Rate:
    def __init__(self, kbps):
        self.speed = kbps * 125
        self.unlimited = aio.Event()
        self.next = 0
        self.total = 0

    async def forward(self, data, out):
        # Reserve bytes on a shared clock. A settings change wakes all waiters.
        while self.speed:
            now = time.monotonic()
            base = self.next if self.next >= now - .020 else now
            self.next = base + len(data) / self.speed
            try:
                await aio.wait_for(self.unlimited.wait(), self.next - now)
            except aio.TimeoutError:
                break
        out.write(data)
        await out.drain()
        self.total += len(data)


async def connect(host, port):
    if not host or not 1 <= port <= 65535 or '%' in host:
        raise ValueError()
    # Pin the checked address. Never expose local services via a device proxy.
    rows = await aio.get_running_loop().getaddrinfo(host, port, family=socket.AF_INET,
                                                    type=socket.SOCK_STREAM)
    for _, _, _, _, (ip, _) in rows[:5]:
        addr = ipaddress.IPv4Address(ip)
        if addr.is_global and not addr.is_multicast and not addr.is_reserved:
            try:
                return await aio.open_connection(ip, port)
            except OSError:
                continue
    raise ValueError()


async def socks(reader, writer):
    version, count = await reader.readexactly(2)
    if version != 5 or 0 not in await reader.readexactly(count):
        writer.write(b'\x05\xff')
        raise ValueError()
    writer.write(b'\x05\x00')
    version, cmd, reserved, kind = await reader.readexactly(4)
    if (version, cmd, reserved) != (5, 1, 0) or kind not in (1, 3):
        writer.write(bytes([5, 7, 0, 1]) + bytes(6))
        raise ValueError()
    if kind == 1:
        host = socket.inet_ntoa(await reader.readexactly(4))
    else:
        length = (await reader.readexactly(1))[0]
        host = (await reader.readexactly(length)).decode('ascii')
    port = int.from_bytes(await reader.readexactly(2), 'big')
    return host, port, None, None


async def http(reader):
    raw = await reader.readuntil(b'\r\n\r\n')
    first, *headers = raw[:-4].split(b'\r\n')
    method, target, version = first.decode('ascii').split(' ')
    if version not in ('HTTP/1.1', 'HTTP/1.0') or any(ord(c)<33 or ord(c)==127 for c in target):
        raise ValueError()
    if method == 'CONNECT':
        url = urlsplit('//' + target)
        if url.path or url.query or url.fragment or url.username is not None:
            raise ValueError()
        return url.hostname, url.port or 443, None, None
    url = urlsplit(target)
    if method not in ('GET','HEAD','POST','PUT','DELETE','OPTIONS','PATCH') or url.scheme != 'http' or url.username is not None:
        raise ValueError()
    path = (url.path or '/') + (('?' + url.query) if url.query else '')
    lines = [f'{method} {path} HTTP/1.1'.encode(), b'Host: '+url.netloc.encode(), b'Connection: close']
    length = None
    for header in headers:
        name, separator, value = header.partition(b':')
        key = name.lower()
        if not separator or not name.replace(b'-',b'').replace(b'_',b'').isalnum() or b'\n' in value or b'\r' in value:
            raise ValueError()
        if key in (b'host',b'connection',b'keep-alive',b'upgrade') or key.startswith(b'proxy-'):
            continue
        if key == b'transfer-encoding':
            raise ValueError()
        if key == b'content-length':
            if length is not None or not value.strip().isdigit():
                raise ValueError()
            length = int(value)
        lines.append(header)
    return url.hostname, url.port or 80, b'\r\n'.join(lines)+b'\r\n\r\n', length or 0


async def pump(reader, writer, rate, left=None):
    while left is None or left > 0:
        size = min(16384, max(8, rate.speed//25)) if rate.speed else 16384
        data = await aio.wait_for(reader.read(size if left is None else min(left, size)), 90)
        if not data:
            if writer.can_write_eof():
                writer.write_eof()
            break
        await rate.forward(data, writer)
        if left is not None:
            left -= len(data)


class Proxy:
    def __init__(self, peer, down, up, delay, allowed=lambda: True):
        self.allowed = allowed
        self.peer = peer
        self.down, self.up = Rate(down), Rate(up)
        self.delay = delay / 1000
        self.active = self.accepted = 0

    async def serve(self, reader, writer, is_socks):
        if not self.allowed() or writer.get_extra_info('peername')[0] != self.peer or self.active >= 64:
            writer.close()
            return
        self.active += 1
        upstream = None
        parsed = False
        tasks = []
        try:
            request = socks(reader, writer) if is_socks else http(reader)
            host, port, head, length = await aio.wait_for(request, 10)
            parsed = True
            await aio.sleep(self.delay)
            if not self.allowed():
                return
            incoming, upstream = await aio.wait_for(connect(host, port), 12)
            if not self.allowed():
                return
            self.accepted += 1
            if head:
                await self.up.forward(head, upstream)
            elif is_socks:
                writer.write(bytes([5, 0, 0, 1])+bytes(6))
            else:
                writer.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            upload = aio.create_task(pump(reader, upstream, self.up, length))
            download = aio.create_task(pump(incoming, writer, self.down))
            tasks = [upload, download]
            await aio.wait(tasks, return_when=aio.FIRST_COMPLETED)
            if upload.done() and not download.done() and not upload.exception():
                await download
        except (OSError, ValueError, aio.IncompleteReadError, aio.LimitOverrunError, aio.TimeoutError):
            if not upstream and is_socks and parsed:
                writer.write(bytes([5, 4, 0, 1])+bytes(6))
            if not upstream and not is_socks:
                writer.write(b'HTTP/1.1 502 Bad Gateway\r\nConnection: close\r\n\r\n')
        finally:
            self.active -= 1
            for task in tasks:
                task.cancel()
            if upstream:
                upstream.close()
            writer.close()
            await aio.gather(*tasks, return_exceptions=True)

    async def listen(self, ip, port, socks_mode):
        return await aio.start_server(lambda r,w: self.serve(r,w,socks_mode),ip,port,limit=32768)


def local(ip):
    addr = ipaddress.IPv4Address(ip)
    return str(addr) if any(addr in ipaddress.ip_network(net) for net in
        ('127.0.0.1/32','10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')) else None


def settings(args):
    values = []
    for key, low, high in [('down_kbps',0,1000000),('up_kbps',0,1000000),
                           ('delay_ms',0,5000),('seconds',5,900)]:
        value = args.get(key)
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f'{key}: {low}–{high}')
        values.append(value)
    return values


class Speed:
    """One desktop-approved listener pair per window. Clients cannot bind sockets."""
    def __init__(self, port):
        self.port = port
        self.lock = threading.Lock()
        self.thread = None

    def start(self, ip, peer, args, valid):
        if not isinstance(ip, str) or not isinstance(peer, str) or not local(ip) or not local(peer) or (ip=='127.0.0.1') != (peer=='127.0.0.1'):
            raise ValueError('Use two private IPv4 addresses or two loopback addresses')
        if ip == peer and ip != '127.0.0.1':
            raise ValueError('Choose a separate device address')
        if not valid():
            raise PermissionError('Inactive session')
        values = settings(args)
        with self.lock:
            if self.thread and self.thread.is_alive():
                raise ValueError('Stop the current proxy first')
            self.valid = valid
            self.key = secrets.token_hex(8)
            self.deadline = time.monotonic()+900
            self.ready = threading.Event()
            self.done = threading.Event()
            self.error = None
            self.thread = threading.Thread(target=self.worker,args=(ip,peer,values),daemon=True)
            self.thread.start()
            if not self.ready.wait(4) or self.error or not self.live():
                self.done.set()
                raise ValueError(self.error or 'Proxy unavailable')
            return self.info()

    def worker(self,ip,peer,values):
        try:
            aio.run(self.serve(ip,peer,values))
        except Exception as exc:
            self.error = str(exc)
        finally:
            self.done.set()
            # Release the validation closure holding the old device and its frame buffers.
            self.valid = lambda: False
            self.ready.set()

    def live(self):
        return not self.done.is_set() and time.monotonic()<self.deadline and self.valid()

    async def serve(self,ip,peer,values):
        self.loop = aio.get_running_loop()
        self.proxy = Proxy(peer, 0, 0, 0, self.live)
        self.configure(values)
        # This thread owns its loop. Close both listeners first, then asyncio.run
        # cancels the active streams instead of awaiting idle clients on shutdown.
        listeners = []
        try:
            for offset in (0, 1):
                listeners.append(await self.proxy.listen(ip, self.port + offset, bool(offset)))
            self.ready.set()
            while self.live():
                if self.until and time.monotonic()>=self.until:
                    self.configure([0,0,0,0])
                await aio.sleep(.1)
        finally:
            for listener in listeners:
                listener.close()

    def configure(self,values):
        down,up,delay,seconds = values
        for rate,kbps in [(self.proxy.down,down),(self.proxy.up,up)]:
            rate.unlimited.set()
            rate.unlimited = aio.Event()
            rate.speed = kbps*125
            rate.next = 0
        self.proxy.delay = delay/1000
        self.until = min(time.monotonic()+seconds,self.deadline) if seconds else 0
        self.values = values

    def info(self):
        down,up,delay,_ = self.values
        now = time.monotonic()
        return dict(active=True,run_id=self.key,http_port=self.port,socks_port=self.port+1,
                    down_kbps=down,up_kbps=up,delay_ms=delay,seconds_left=max(0,round(self.until-now)),
                    lease_left=max(0,round(self.deadline-now)),connections=self.proxy.accepted,
                    downloaded=self.proxy.down.total,uploaded=self.proxy.up.total)

    def call(self,name,args):
        with self.lock:
            if not self.thread or not self.thread.is_alive() or not self.live():
                if name=='speed_status':
                    return dict(active=False)
                raise PermissionError('Start and authorize the proxy in the desktop window first')
            if name=='speed_status':
                return self.info()
            if args.get('run_id')!=self.key:
                raise PermissionError('Proxy session changed')
            if name=='speed_stop':
                self.done.set()
                self.thread.join(1)
                return dict(active=False)
            if name not in ('speed_set','speed_release'):
                raise ValueError('Unknown proxy operation')
            values = settings(args) if name=='speed_set' else [0,0,0,0]
            changed = threading.Event()
            def update():
                if self.live():
                    self.configure(values)
                changed.set()
            self.loop.call_soon_threadsafe(update)
            if not changed.wait(1) or not self.live():
                raise PermissionError('Proxy expired')
            return self.info()
