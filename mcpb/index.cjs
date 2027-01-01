// Only the explicitly reviewed Lite catalog is reachable through this bundle.
'use strict';
const {createConnection} = require('node:net');
const {homedir} = require('node:os');
const {join} = require('node:path');
const {createInterface} = require('node:readline');
const {tools, version} = require('./catalog.json');
const names = new Set(tools.map(tool => tool.name));
const path = join(homedir(), 'Library/Application Support/iOSMirrorCopilot/main.sock');

function readFrameData(name, args) {
  return new Promise((resolve, reject) => {
    if (!names.has(name)) return reject(Error('Tool unavailable in Lite'));
    const id = args?.window_id ?? 'main';
    if (typeof id !== 'string' || !/^(main|w[0-9a-f]{8})$/.test(id)) return reject(Error('Invalid window'));
    const socket = createConnection(path.replace(/main[.]sock$/, id + '.sock'));
    const chunks = [];
    socket.setTimeout(45000, () => socket.destroy(Error('Desktop timed out')));
    socket.on('error', error => reject(error.code === 'ENOENT'
      ? Error('Open Mirror Copilot for iOS on this Mac first') : error));
    socket.on('data', data => {
      if (socket.bytesRead > 32 * 1024 * 1024) socket.destroy(Error('Response too large'));
      else chunks.push(data);
    });
    socket.on('end', () => {
      try {
        const reply = JSON.parse(Buffer.concat(chunks).toString('utf8'));
        if (reply.error && Object.keys(reply).length === 1) throw Error(reply.error);
        if (name === 'mirror_capabilities') reply.tools = [...names];
        resolve(reply);
      } catch (err) { reject(err); }
    });
    socket.write(JSON.stringify({name:name.slice(7), args}) + '\n');
  });
}

async function request({method,params = {}}) {
  switch (method) {
    case 'initialize': {
      const protocols = ['2025-11-25','2025-06-18','2025-03-26','2024-11-05'];
      return {protocolVersion:protocols.includes(params.protocolVersion) ? params.protocolVersion : protocols[0],
        capabilities:{tools:{}}, serverInfo:{name:'ios-mirror-copilot',version}};
    }
    case 'ping': return {};
    case 'tools/list': return {tools};
    case 'tools/call':
      try {
        const reply = await readFrameData(params.name,params.arguments || {});
        const content = [];
        if (['mirror_screenshot','mirror_timeline'].includes(params.name) && reply.data) {
          content.push({type:'image',mimeType:reply.mimeType,data:reply.data});
          delete reply.data;
        }
        content.push({type:'text',text:JSON.stringify(reply)});
        return {content,isError:false};
      } catch (err) {
        return {content:[{type:'text',text:err.message}],isError:true};
      }
    default: throw Error('Method not found');
  }
}

async function main() {
  for await (const line of createInterface({input:process.stdin})) {
    let id = null;
    try {
      const message = JSON.parse(line);
      if (message.id === undefined) continue;
      id = message.id;
      console.log(JSON.stringify({jsonrpc:'2.0',id,result:await request(message)}));
    } catch (err) {
      console.log(JSON.stringify({jsonrpc:'2.0',id,error:{code:id===null?-32700:-32601,message:err.message}}));
    }
  }
}
main();
