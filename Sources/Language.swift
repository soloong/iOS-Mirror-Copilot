import AppKit

let languageNames = ["简体中文", "English", "日本語", "한국어", "Deutsch", "Français", "Español"]
let languageIndex: Int = {
  #if SNAPSHOT
    if let index = Int(ProcessInfo.processInfo.environment["PREVIEW_LANGUAGE"] ?? ""),
      languageNames.indices.contains(index)
    {
      return index
    }
  #endif
  let preferred = Locale.preferredLanguages.first?.prefix(2) ?? "en"
  let system = ["zh", "en", "ja", "ko", "de", "fr", "es"].firstIndex(of: String(preferred)) ?? 1
  return languageNames.firstIndex(of: UserDefaults.standard.string(forKey: "language") ?? "")
    ?? system
}()

extension Desktop {
  @objc func languageSelected(_ sender: NSMenuItem) {
    UserDefaults.standard.set(sender.title, forKey: "language")
    info.stringValue = sender.title + " · Restart / 重启后生效"
  }
}

func tr(_ key: String) -> String {
  translations[key]?[languageIndex] ?? key
}

private let translations: [String: [String]] = {
  let rows = """
    连接 iPhone 或 iPad|Connect iPhone or iPad|iPhone または iPad を接続|iPhone 또는 iPad 연결|iPhone oder iPad verbinden|Connecter un iPhone ou iPad|Conectar iPhone o iPad
    使用 USB 连接设备，或选择本机 WDA 服务|Connect over USB or select local WDA|USB またはローカル WDA を選択|USB 또는 로컬 WDA 선택|USB oder lokales WDA wählen|Choisir USB ou WDA local|Selecciona USB o WDA local
    首次连接|First connection|初回接続|첫 연결|Erste Verbindung|Première connexion|Primera conexión
    连接并解锁设备|Unlock your device|ロックを解除|잠금 해제|Gerät entsperren|Déverrouiller l’appareil|Desbloquea el dispositivo
    使用 USB 数据线，按提示信任这台 Mac。|Use USB and trust this Mac.|USB 接続で Mac を信頼します。|USB 연결 후 Mac을 신뢰하세요.|Über USB diesem Mac vertrauen.|Utiliser USB et approuver ce Mac.|Usa USB y confía en este Mac.
    开启开发者模式|Enable Developer Mode|デベロッパモード|개발자 모드 켜기|Entwicklermodus aktivieren|Activer le mode développeur|Activa el modo desarrollador
    在设备的「隐私与安全性」中开启。|Open Privacy & Security in Settings.|「プライバシーとセキュリティ」を開きます。|개인정보 보호 및 보안에서 켜세요.|Unter Datenschutz und Sicherheit.|Dans Confidentialité et sécurité.|En Privacidad y seguridad.
    准备 WebDriverAgent|Set up WebDriverAgent|WebDriverAgent の準備|WebDriverAgent 설정|WebDriverAgent einrichten|Configurer WebDriverAgent|Configura WebDriverAgent
    已有 WDA 时，可直接点击顶部连接设备。|If WDA is running, click Connect.|WDA 起動済みなら接続をクリック。|WDA 실행 중이면 연결을 누르세요.|Bei aktivem WDA auf Verbinden klicken.|Si WDA est actif, cliquer sur Connecter.|Si WDA está activo, pulsa Conectar.
    本机模式可复用已有服务，无需重新签名。|Local WDA needs no new signing.|ローカル WDA の再署名は不要です。|로컬 WDA 재서명이 필요 없습니다.|Lokales WDA ohne neue Signatur.|WDA local sans nouvelle signature.|WDA local sin nueva firma.
    开发环境|Environment|環境|환경|Umgebung|Environnement|Entorno
    没有连接设备？|No device?|デバイスなし？|기기 없음?|Kein Gerät?|Aucun appareil ?|¿Sin dispositivo?
    准备 WDA|Prepare WDA|WDA 準備|WDA 준비|WDA einrichten|Préparer WDA|Preparar WDA
    获取 Xcode|Get Xcode|Xcode を入手|Xcode 받기|Xcode laden|Obtenir Xcode|Obtener Xcode
    已找到 Xcode|Xcode ready|Xcode 検出|Xcode 준비됨|Xcode bereit|Xcode prêt|Xcode listo
    未安装 Xcode|Xcode missing|Xcode 未検出|Xcode 없음|Xcode fehlt|Xcode absent|Falta Xcode
    已检测到 Xcode|Xcode detected|Xcode 検出|Xcode 감지됨|Xcode erkannt|Xcode détecté|Xcode detectado
    本机 WDA · localhost|Local WDA · localhost|ローカル WDA · localhost|로컬 WDA · localhost|WDA · localhost|WDA · localhost|WDA · localhost
    目标应用 Bundle ID|App Bundle ID|Bundle ID|Bundle ID|Bundle ID|Bundle ID|Bundle ID
    发送到已聚焦的输入框|Text for focused field|入力する文字|입력할 텍스트|Text für Eingabefeld|Texte à envoyer|Texto a enviar
    操作结果将显示在这里。|Results appear here.|結果がここに表示されます。|결과가 여기에 표시됩니다.|Hier erscheinen Ergebnisse.|Les résultats apparaîtront ici.|Los resultados aparecerán aquí.
    开启 15 分钟自动测试？|Enable automation for 15 minutes?|自動テストを15分間許可しますか？|15분간 자동 테스트 허용?|Automatik für 15 Minuten erlauben?|Autoriser 15 min d’automatisation ?|¿Activar automatización durante 15 min?
    完整 MCP 和 CLI 将能点击、滑动、输入及回放。切换到手动操作或观看模式即可撤销。|Full MCP and CLI can tap, swipe, type and replay. Switch to Manual or Watch to revoke.|Full MCP と CLI にタップ、スワイプ、入力、再生を許可します。手動か表示のみに戻すと解除されます。|Full MCP 및 CLI에 탭, 스와이프, 입력, 재생을 허용합니다. 수동 또는 보기로 전환하면 해제됩니다.|Full MCP und CLI dürfen tippen, wischen, Text eingeben und Tests abspielen. Manuell oder Ansehen widerruft den Zugriff.|Full MCP et CLI peuvent toucher, balayer, saisir et rejouer. Passer en mode manuel ou lecture pour révoquer.|Full MCP y CLI podrán tocar, deslizar, escribir y reproducir. Cambia a Manual o Ver para revocar.
    应用管理|Applications|アプリ管理|앱 관리|Apps|Applications|Aplicaciones
    历史画面|Review frame|フレーム確認|프레임 보기|Bild anzeigen|Voir l’image|Ver fotograma
    应用|Apps|アプリ|앱|Apps|Apps|Apps
    保存截图|Screenshot|画面保存|화면 저장|Screenshot|Capture|Captura
    视觉分析|Visual analysis|画像解析|화면 분석|Bildanalyse|Analyse visuelle|Análisis visual
    变化回看与轨迹|History and gestures|履歴と操作|기록 및 동작|Verlauf und Gesten|Historique et gestes|Historial y gestos
    整屏|Full screen|画面全体|전체 화면|Vollbild|Plein écran|Pantalla completa
    拖动选择 · Esc 取消|Drag to select · Esc to cancel|ドラッグで選択 · Esc で取消|드래그 선택 · Esc 취소|Ziehen · Esc zum Abbrechen|Glisser · Échap pour annuler|Arrastra · Esc para cancelar
    已开启|On|有効|켜짐|Aktiv|Activé|Activo
    未开启|Off|無効|꺼짐|Aus|Désactivé|Inactivo
    操作录制|Record gestures|操作を記録|동작 기록|Gesten aufzeichnen|Enregistrer les gestes|Grabar gestos
    录制中|Recording|記録中|기록 중|Aufnahme läuft|Enregistrement|Grabando
    用例验证|Test cases|テストケース|테스트 사례|Testfälle|Cas de test|Casos de prueba
    需自动测试|Enable Automation|自動テストが必要|자동 테스트 필요|Automatik erforderlich|Activer le mode automatique|Activa el modo automático
    已授权归档|Archiving allowed|保存許可済み|보관 허용됨|Archiv erlaubt|Archivage autorisé|Archivo autorizado
    未授权归档|Archive approval needed|保存許可が必要|보관 허용 필요|Archivfreigabe erforderlich|Autoriser l’archivage|Autoriza el archivo
    已授权|Authorized|許可済み|허용됨|Erlaubt|Autorisé|Autorizado
    未授权|Not authorized|未許可|권한 없음|Nicht erlaubt|Non autorisé|Sin autorización
    屏幕录制|Screen recording|画面録画|화면 녹화|Bildschirmaufnahme|Enregistrement vidéo|Grabar pantalla
    需模拟器授权|Allow simulator access|シミュレータ許可が必要|시뮬레이터 허용 필요|Simulator freigeben|Autoriser le simulateur|Autoriza el simulador
    暂无历史画面|No recent frames|履歴なし|최근 화면 없음|Keine Bilder|Aucune image|Sin fotogramas
    目标帧率|Target frame rate|目標フレームレート|목표 프레임 속도|Zielbildrate|Fréquence cible|Frecuencia objetivo
    手动操作|Manual|手動|수동|Manuell|Manuel|Manual
    自动测试|Automation|自動テスト|자동 테스트|Automatik|Automatique|Automático
    观看模式|Watch|表示のみ|보기|Ansehen|Lecture|Ver
    连接|Setup|接続|연결|Setup|Accès|Conexión
    识别|Inspect|認識|인식|Prüfen|Inspecter|Ver
    自动化|Replay|再生|재생|Test|Rejouer|Repetir
    性能|Metrics|性能|성능|Messung|Mesures|Métricas
    连接设备|Connect|接続|연결|Verbinden|Connecter|Conectar
    断开连接|Disconnect|切断|해제|Trennen|Déconnecter|Desconectar
    工具|Tools|ツール|도구|Tools|Outils|Herramientas
    诊断|Diagnostics|診断|진단|Diagnose|Diagnostic|Diagnóstico
    接入 MCP|MCP|MCP|MCP|MCP|MCP|MCP
    刷新环境|Refresh|更新|새로고침|Aktualisieren|Actualiser|Actualizar
    打开图片|Open image|画像を開く|이미지 열기|Bild öffnen|Ouvrir|Abrir
    识别文字|OCR|OCR|OCR|OCR|OCR|OCR
    控件树|UI tree|UI ツリー|UI 트리|UI-Baum|Arbre UI|Árbol UI
    图片|Image|画像|이미지|Bild|Image|Imagen
    发送|Send|送信|전송|Senden|Envoyer|Enviar
    录制|Record|記録|기록|Start|Capturer|Grabar
    生成用例|Generate|生成|생성|Plan|Plan|Plan
    回放一次|Replay|再生|재생|Abspielen|Rejouer|Repetir
    操作结果|Results|結果|결과|Ergebnis|Résultat|Resultado
    复制|Copy|コピー|복사|Kopieren|Copier|Copiar
    导出|Export|出力|내보내기|Export|Exporter|Exportar
    停止任务|Stop|停止|중지|Stopp|Arrêter|Parar
    查看报告|Report|レポート|보고서|Bericht|Rapport|Informe
    采样 15 秒|15 s|15 秒|15초|15 s|15 s|15 s
    授权归档|Archive|保存許可|보관 허용|Archiv|Archiver|Archivar
    追踪 5 秒|Trace 5s|追跡 5秒|추적 5초|Trace 5s|Trace 5s|Traza 5s
    继续|Continue|続行|계속|Weiter|Continuer|Continuar
    取消|Cancel|キャンセル|취소|Abbrechen|Annuler|Cancelar
    新建窗口|New window|新規ウインドウ|새 창|Neues Fenster|Nouvelle fenêtre|Nueva ventana
    模拟器|Simulators|シミュレータ|시뮬레이터|Simulatoren|Simulateurs|Simuladores
    启动模拟器|Boot simulator|起動|시작|Simulator starten|Démarrer|Iniciar simulador
    授权模拟器管理|Allow simulator management|管理を許可|관리 허용|Verwaltung erlauben|Autoriser la gestion|Autorizar gestión
    开启画面回看|Enable history|履歴を有効化|기록 켜기|Verlauf aktivieren|Activer l’historique|Activar historial
    停止回看并清空|Stop and clear history|履歴を消去|기록 삭제|Verlauf löschen|Effacer l’historique|Borrar historial
    操作轨迹|Timeline|履歴|타임라인|Zeitachse|Chronologie|Cronología
    历史帧 OCR|History OCR|履歴 OCR|기록 OCR|Verlauf OCR|Historique OCR|Historial OCR
    建立基准|Set baseline|基準を設定|기준 설정|Referenz setzen|Définir la référence|Definir referencia
    等待稳定|Wait for stability|安定待ち|안정 대기|Stabilität abwarten|Attendre la stabilité|Esperar estabilidad
    等待变化|Wait for change|変化待ち|변경 대기|Änderung abwarten|Attendre un changement|Esperar cambios
    框选区域|Select region|範囲選択|영역 선택|Bereich wählen|Sélectionner la zone|Seleccionar área
    清除选区|Clear selection|選択解除|선택 해제|Auswahl aufheben|Désélectionner|Borrar selección
    区域 OCR|Region OCR|範囲 OCR|영역 OCR|Bereich OCR|OCR de zone|OCR de área
    查找颜色|Find color|色を検索|색상 찾기|Farbe suchen|Chercher une couleur|Buscar color
    匹配模板|Match template|テンプレート検索|템플릿 찾기|Vorlage suchen|Chercher un modèle|Buscar plantilla
    对比基准|Compare baseline|基準と比較|기준 비교|Vergleichen|Comparer|Comparar
    编辑断言|Edit assertions|検証を編集|검증 편집|Prüfungen bearbeiten|Modifier les assertions|Editar aserciones
    添加|Add|追加|추가|Hinzufügen|Ajouter|Añadir
    验证|Verify|検証|검증|Prüfen|Vérifier|Verificar
    清空|Clear|消去|지우기|Leeren|Effacer|Borrar
    导入 JSON|Import JSON|JSON 読込|JSON 가져오기|JSON laden|Importer JSON|Importar JSON
    运行用例|Run case|ケース実行|테스트 실행|Test ausführen|Exécuter le test|Ejecutar prueba
    执行并验证|Act and verify|操作と検証|실행 및 검증|Ausführen und prüfen|Exécuter et vérifier|Ejecutar y verificar
    连续操作|Sequence|連続操作|연속 작업|Abfolge|Séquence|Secuencia
    启动应用|Launch app|アプリ起動|앱 실행|App starten|Lancer l’app|Iniciar app
    停止应用|Stop app|アプリ停止|앱 중지|App beenden|Arrêter l’app|Detener app
    安装应用|Install app|インストール|앱 설치|App installieren|Installer l’app|Instalar app
    卸载应用|Uninstall app|アンインストール|앱 삭제|App entfernen|Désinstaller l’app|Desinstalar app
    打开外链|Open URL|URL を開く|URL 열기|URL öffnen|Ouvrir une URL|Abrir URL
    进程采样|Sample process|プロセス計測|프로세스 측정|Prozess messen|Mesurer le processus|Medir proceso
    应用日志|App logs|アプリログ|앱 로그|App-Protokoll|Journaux|Registros
    崩溃摘要|Crash summary|クラッシュ概要|충돌 요약|Abstürze|Plantages|Fallos
    录屏 15 秒|Record screen 15s|画面録画 15秒|화면 녹화 15초|Aufnehmen 15s|Enregistrer 15s|Grabar 15s
    停止录屏|Stop video|録画停止|녹화 중지|Aufnahme beenden|Arrêter la vidéo|Parar vídeo
    性能对比|Compare metrics|性能比較|성능 비교|Messwerte vergleichen|Comparer les mesures|Comparar métricas
    HTML 报告|HTML report|HTML レポート|HTML 보고서|HTML-Bericht|Rapport HTML|Informe HTML
    """
  var result: [String: [String]] = [:]
  for line in rows.split(separator: "\n") {
    let parts = line.split(separator: "|").map(String.init)
    if parts.count == 7 { result[parts[0]] = parts }
  }
  return result
}()
