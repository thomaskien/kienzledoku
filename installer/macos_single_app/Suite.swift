import Cocoa
import CryptoKit
typealias Obj = [String:Any]
let fm = FileManager.default
let bundle = Bundle.main
let res = bundle.resourceURL!
let helper = bundle.bundleURL.appendingPathComponent("Contents/Helpers/kienzleconnect")
let home = fm.homeDirectoryForCurrentUser
#if SUITE_TEST
let root = URL(fileURLWithPath: ProcessInfo.processInfo.environment["KD_TEST_ROOT"]!)
let apps = root.appendingPathComponent("Applications")
let userApps = root.appendingPathComponent("User/Applications")
let systemDir = root.appendingPathComponent("system")
let profile = root.appendingPathComponent("profile/config.toml")
#else
let apps = URL(fileURLWithPath:"/Applications")
let userApps = home.appendingPathComponent("Applications")
let systemDir = URL(fileURLWithPath:"/Library/Application Support/KienzleDoku")
let profile = home.appendingPathComponent("Library/Application Support/Kienzledoku/config.toml")
#endif
let systemFile = systemDir.appendingPathComponent("kienzledoku.toml")
let installerVersion = bundle.object(forInfoDictionaryKey:"CFBundleShortVersionString") as? String ?? ""
let python:String? = ["/opt/homebrew/opt/python@3.12/bin/python3.12","/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12","/opt/homebrew/bin/python3.12","/usr/local/opt/python@3.12/bin/python3.12","/opt/local/bin/python3.12","/usr/local/bin/python3.12"].first { path in
    guard fm.isExecutableFile(atPath:path) else {return false}
    let code="import sys; sys.exit(0 if sys.implementation.name=='cpython' and sys.version_info[:2]==(3,12) else 1)"
    return (try? run(path,["-I","-B","-S","-c",code])) != nil
}
let commander = bundle.bundleURL.appendingPathComponent("Contents/Helpers/Commander installieren.app")
let bench = res.appendingPathComponent("KienzleBench 1.4.command")
let priorManager = apps.appendingPathComponent("KienzleDoku Module.app")
let priorManagerID = "de.kienzledoku.modules"
let modules = ["record","sms","ocr","befundwand","sumup","datenpflege"]
let order = ["connect","record","diktat","sms","ocr","befundwand"]
#if arch(arm64)
let silicon = true
#else
let silicon = false
#endif
struct Failure: LocalizedError {
    let text:String
    init(_ s:String) { text=s }
    var errorDescription:String? {text}
}
struct Package:Decodable {
    let name:String, identifier:String, version:String, executable:String, sha256:String, binary:String, resources:String
    var dest:URL { apps.appendingPathComponent(name) }
    var bin:URL { dest.appendingPathComponent("Contents/MacOS/"+executable) }
    var zip:URL { res.appendingPathComponent(name+".zip") }
}
let catalog = try! JSONDecoder().decode([String:Package].self,from:Data(contentsOf:res.appendingPathComponent("catalog.json")))
func exists(_ url:URL)->Bool { fm.fileExists(atPath:url.path) }
func digest(_ data:Data)->String {SHA256.hash(data:data).map{String(format:"%02x",$0)}.joined()}
func json(_ obj:Obj)throws->Data {try JSONSerialization.data(withJSONObject:obj,options:[.sortedKeys])}
func read(_ data:Data)throws->Obj {
    guard let o=try JSONSerialization.jsonObject(with:data) as? Obj else {throw Failure("Ungültige Antwort.")}
    return o
}
func string(_ obj:Obj,_ name:String)->String {obj[name] as? String ?? ""}
func object(_ obj:Obj,_ name:String)->Obj {obj[name] as? Obj ?? [:]}
func run(_ tool:String,_ args:[String],_ data:Data?=nil)throws->Data {
    let task=Process(), stdout=Pipe(), stdin=Pipe(), stderr=Pipe()
    task.executableURL=URL(fileURLWithPath:tool)
    task.arguments=args
    task.standardInput=stdin
    task.standardOutput=stdout
    task.standardError=stderr
    var env=ProcessInfo.processInfo.environment
    #if !SUITE_TEST
    for name in ["KIENZLEDOKU_CONFIG_DIR","KIENZLEDOKU_PYTHON","PYTHONPATH","PYTHONHOME"] {env.removeValue(forKey:name)}
    #endif
    task.environment=env
    try task.run()
    if let d=data {try stdin.fileHandleForWriting.write(contentsOf:d)}
    try stdin.fileHandleForWriting.close()
    let output=stdout.fileHandleForReading.readDataToEndOfFile()
    let error=stderr.fileHandleForReading.readDataToEndOfFile()
    task.waitUntilExit()
    guard task.terminationStatus==0 else {
        let detail = tool==helper.path ? String(decoding:error.prefix(500),as:UTF8.self) : ""
        throw Failure(detail.isEmpty ? "Prüfung fehlgeschlagen (\(URL(fileURLWithPath:tool).lastPathComponent)). Bitte Voraussetzungen und Schreibrechte prüfen." : detail)
    }
    return output
}
func connect(_ command:String,_ data:Obj=[:])throws->Obj {
    try read(run(helper.path,[command],json(data)))
}
func verify(_ url:URL)throws {
    _ = try run("/usr/bin/codesign",["--verify","--strict","--deep",url.path])
}
func version(_ url:URL,_ p:Package)throws->String {
    if (try? fm.destinationOfSymbolicLink(atPath:url.path)) != nil {throw Failure("Verknüpfung am Ziel prüfen: "+url.path)}
    if !exists(url){return ""}
    let meta=url.appendingPathComponent("Contents/Info.plist")
    guard let info=(try? PropertyListSerialization.propertyList(from:Data(contentsOf:meta),format:nil)) as? Obj,
          string(info,"CFBundleIdentifier")==p.identifier, !string(info,"CFBundleShortVersionString").isEmpty
    else {throw Failure("Fremde oder unvollständige App bleibt erhalten: "+url.path)}
    return string(info,"CFBundleShortVersionString")
}
func checkArchive(_ p:Package)throws {
    if try digest(Data(contentsOf:p.zip,options:.mappedIfSafe)) != p.sha256 {throw Failure("Abweichende Prüfsumme für "+p.name)}
}
// Only the two Applications folders are eligible. Never follow a link to an
// app, a different Applications folder or a substituted part of the bundle.
func legacyPaths()->[URL] {
    var paths=[URL]()
    for folder in [apps,userApps] {
        guard (try? fm.attributesOfItem(atPath:folder.path)[.type] as? FileAttributeType) == .typeDirectory,
              let names=try? fm.contentsOfDirectory(atPath:folder.path) else {continue}
        for name in names.sorted() where name.lowercased()=="kienzledoku.app" {
            paths.append(folder.appendingPathComponent(name))
        }
    }
    return paths
}
struct LegacyRecord: Equatable {
    let url:URL, version:String, identity:String
    init?(_ app:URL) {
        let p=catalog["record"]!
        guard let attrs=try? fm.attributesOfItem(atPath:app.path),
              attrs[.type] as? FileAttributeType == .typeDirectory,
              let number=attrs[.systemFileNumber] as? NSNumber else {return nil}
        for dir in ["Contents","Contents/MacOS","Contents/Resources","Contents/Resources/payload"] {
            guard (try? fm.attributesOfItem(atPath:app.appendingPathComponent(dir).path)[.type] as? FileAttributeType) == .typeDirectory else {return nil}
        }
        let meta=app.appendingPathComponent("Contents/Info.plist")
        let bin=app.appendingPathComponent("Contents/MacOS/"+p.executable)
        let payload=app.appendingPathComponent("Contents/Resources/payload/kienzledoku.py")
        for file in [meta,bin,payload] {
            guard (try? fm.attributesOfItem(atPath:file.path)[.type] as? FileAttributeType) == .typeRegular else {return nil}
        }
        guard fm.isExecutableFile(atPath:bin.path), let data=try? Data(contentsOf:meta),
              let info=(try? PropertyListSerialization.propertyList(from:data,format:nil)) as? Obj,
              string(info,"CFBundleIdentifier")==p.identifier, string(info,"CFBundlePackageType")=="APPL",
              string(info,"CFBundleExecutable")==p.executable else {return nil}
        let v=string(info,"CFBundleShortVersionString")
        guard v.range(of:#"^[0-9]+(\.[0-9]+){1,2}$"#,options:.regularExpression) != nil,
              v.compare(p.version,options:.numeric) != .orderedDescending else {return nil}
        url=app
        version=v
        identity=number.stringValue+"-"+digest(data)
    }
}
func state(_ legacy:[LegacyRecord]=legacyPaths().compactMap(LegacyRecord.init),overview:Bool=true)throws->Obj {
    var info=try connect("--suite-info")
    var installed=[String:String]()
    for (id,p) in catalog {installed[id]=try version(p.dest,p)}
    installed["legacy"]=legacy.first?.version ?? ""
    if let attrs=try? fm.attributesOfItem(atPath:priorManager.path),
       attrs[.type] as? FileAttributeType == .typeDirectory,
       let old=Bundle(url:priorManager), old.bundleIdentifier==priorManagerID,
       old.object(forInfoDictionaryKey:"CFBundleShortVersionString") as? String=="2.0",
       old.executableURL?.lastPathComponent=="modules" {
        installed["priorManager"]="2.0"
    }
    info["installerVersion"]=installerVersion
    info["installed"]=installed
    info["silicon"]=silicon
    info["server"]=exists(commander)
    info["python"]=python != nil
    info["ocrWrite"]=exists(home.appendingPathComponent("Library/Application Support/KienzleDoku/OCR/apply"))
    if overview {
        info["networks"]=networkSuggestions()
        info["checks"]=try preflight([:])
        info["ram"]=Int(ProcessInfo.processInfo.physicalMemory>>30)
        info["commanderState"]=commanderState()
        info["resume"]=try? loadProfile(pendingProfile,local:true)
        var updates=[String:String]()
        for (id,p) in catalog {
            let v=installed[id] ?? ""
            if v.isEmpty {continue}
            if v.compare(p.version,options:.numeric) == .orderedDescending {updates[id]="newer"}
            else if v != p.version || !matches(id,p) {updates[id]="update"}
        }
        info["updates"]=updates
    }
    return info
}
struct Plan {
    var request=Obj(), record=Obj(), lines=[String](), install=[String](), remove=[String]()
    var legacy=[LegacyRecord](), useConnect=true, removeConnect=false, retireManager=false
    var fingerprint=""
}
func plan(_ input:Obj)throws->Plan {
    let paths=legacyPaths(), legacy=paths.compactMap(LegacyRecord.init)
    let info=try state(legacy,overview:false), cfg=object(info,"config"), installed=object(info,"installed")
    guard string(info,"revision")==string(input,"revision"), string(info,"profile")==string(input,"profile") else {throw Failure("Einstellungen geändert. Bitte neu laden.")}
    let selections=object(input,"selection"), urls=object(input,"urls")
    var draft=Plan(), changes=[Obj]()
    let previous=object(cfg,"modules"), target=string(input,"target"), ca=string(input,"ca")
    let old = !legacy.isEmpty
    let recordRequested = string(selections,"record")=="local"
    let updating = order.filter{string(selections,$0)=="update"}
    for id in updating {
        guard !string(installed,id).isEmpty, id != "ocr" || silicon else {throw Failure("Nur vorhandene, unterstützte Apps können aktualisiert werden.")}
        draft.install.append(id)
    }
    if !updating.isEmpty {draft.lines.append("Für reine App-Updates bleiben Rollen und Einstellungen erhalten.")}
    if input["retireManager"] as? Bool==true {
        guard string(installed,"priorManager")=="2.0" else {throw Failure("Die bisherige Modulverwaltung wurde nicht eindeutig erkannt.")}
        draft.retireManager=true
        draft.lines.append("Alte Modulverwaltung entfernen · "+priorManager.path)
    }
    draft.removeConnect = string(input,"connectMode")=="remove"
    if draft.removeConnect {
        guard !updating.contains("connect") else {throw Failure("Connect kann nicht gleichzeitig aktualisiert und entfernt werden.")}
        guard !string(installed,"connect").isEmpty else {throw Failure("Connect ist bereits entfernt.")}
        for id in modules {
            let mode=string(selections,id), prior=object(previous,id)
            let active=["local","server"].contains(mode) || (["keep","update",""].contains(mode) && prior["enabled"] as? Bool==true)
            if active || object(prior,"service")["enabled"] as? Bool==true {
                throw Failure("Connect wird noch für \(id) benötigt. Bitte die aktiven Funktionen zuerst deaktivieren oder entfernen.")
            }
        }
        draft.remove.append("connect")
    }
    if recordRequested && string(info,"profile")=="invalid" {throw Failure("Vorhandene Record-Einstellungen können nicht sicher übernommen werden.")}
    if string(selections,"diktat")=="local" && !recordRequested && (string(installed,"record").isEmpty || string(selections,"record")=="remove") {throw Failure("Diktat benötigt KienzleDoku record. Bitte Record ebenfalls installieren.")}
    if string(selections,"record")=="remove" && !string(installed,"diktat").isEmpty && string(selections,"diktat") != "remove" {throw Failure("Diktat benötigt die Record-Laufzeit. Diktat ebenfalls entfernen oder Record behalten.")}
    if ["record","sms","befundwand","diktat"].contains(where:{string(selections,$0)=="local"}) && python==nil {throw Failure("Für diese Auswahl zuerst Python 3.12 von python.org installieren.")}
    for id in modules+["diktat"] {
        let mode=string(selections,id)
        if mode=="keep" || mode=="update" || mode.isEmpty {continue}
        guard ["remove","off","local","server"].contains(mode) else {throw Failure("Auswahl prüfen.")}
        if mode=="server" && ["diktat","record","sms"].contains(id) {throw Failure("Ungültige Serverauswahl.")}
        if mode=="local" {
            guard catalog[id] != nil, id != "ocr" || silicon else {throw Failure("Diese lokale Anwendung ist auf diesem Mac nicht verfügbar.")}
            if id=="ocr" {
                for file in ocrTools where !fm.isExecutableFile(atPath:"/opt/homebrew/"+file) {throw Failure("Für lokale OCR fehlt /opt/homebrew/"+file+". Siehe Installationsanleitung.")}
                draft.lines.append(string(installed,id).isEmpty ? (input["firstWrite"] as? Bool == true ? "OCR · Schreiben nur nach Einzelbestätigung" : "OCR · Testbetrieb") : "OCR · bisherigen Modus beibehalten")
            }
            if id=="befundwand" && !["/opt/homebrew/bin","/usr/local/bin"].contains(where:{ fm.isExecutableFile(atPath:$0+"/pdftoppm") }) {throw Failure("Für die lokale Befundwand zuerst Poppler installieren. Alternativ Server wählen.")}
            draft.install.append(id)
        } else if mode=="remove",catalog[id] != nil,!string(installed,id).isEmpty {
            draft.remove.append(id)
        }
        if id=="diktat" {continue}
        var change:Obj=["module":id,"role":"workstation","enabled":["local","server"].contains(mode)]
        if mode=="remove" {
            if id != "record" {change["adapter"]=""}
            if id != "record" && id != "sms" {
                change["mode"]="server"
                change["url"]=""
                change["ca_file"]=""
            }
            if id=="datenpflege" {
                draft.lines.append("Datenpflege · lokales Standard-iPad und lokale Zuordnungen entfernen. Die gemeinsame iPad-Liste bleibt erhalten.")
                change["workstation"]=""
                change["default_device"]=""
                change["devices"]=[Obj]()
            }
            draft.lines.append("Arbeitsplatz-Zuordnung entfernen · "+id+" · Server und Nutzerdaten bleiben erhalten")
        } else if mode=="off" {
            draft.lines.append("Deaktivieren · "+id+" · Einstellungen behalten")
        }
        if mode=="local" && id != "record" {change["adapter"]=catalog[id]!.bin.path}
        if mode=="server" || (mode=="local" && id != "record" && id != "sms") {
            change["mode"]=mode
            let url=mode=="server" ? string(urls,id) : ""
            change["url"]=url
            let prev=object(previous,id)
            if mode=="local" || url != string(prev,"url") {change["ca_file"]=""}
            if mode=="server" {change["adapter"]=""}
            if id=="datenpflege" {
                // Connect owns both the old number aliases and the local default.
                // A role update must never round-trip these through the installer.
                let current=string(installed,"connect")
                if !current.isEmpty && current.compare("2.2.0",options:.numeric) == .orderedAscending &&
                    input["connect"] as? Bool != true && !updating.contains("connect") {
                    throw Failure("Datenpflege benötigt Connect 2.2.0. Bitte auch Connect aktualisieren.")
                }
                if let path=input["datenpflegeCA"] as? String {
                    if !path.isEmpty && url != string(prev,"url") && path == string(prev,"ca_file") &&
                        string(input,"datenpflegeCAFor") != url {
                        throw Failure("CA-Datei für die neue Datenpflege-Adresse erneut prüfen.")
                    }
                    change["ca_file"]=path
                    if path != string(prev,"ca_file") {
                        draft.lines.append("Datenpflege · "+(path.isEmpty ? "Systemzertifikate verwenden":"CA-Datei "+path))
                    }
                }
                draft.lines.append("Datenpflege · zuerst den Linux-Server auf 1.1.1 aktualisieren. iPads anschließend in Connect verwalten.")
            }
        }
        if mode=="server" {draft.lines.append(id+" · Server "+string(urls,id))}
        if mode=="local" {draft.lines.append(id+" · an diesem Arbeitsplatz aktivieren")}
        changes.append(change)
    }
    let pins=input["pins"] as? [Obj] ?? []
    draft.useConnect = !pins.isEmpty || !changes.isEmpty || (!draft.removeConnect && input["connect"] as? Bool == true)
    if draft.useConnect {
        if old && !recordRequested && string(info,"revision").isEmpty && string(selections,"record")=="keep" && string(object(object(info,"record"),"connection"),"mode")=="connect" {
            throw Failure("Bisherige Record-Verbindung erkannt. Bitte Record zur Übernahme auswählen oder den Aufruf bewusst deaktivieren.")
        }
        if !draft.removeConnect && !draft.install.contains("connect") && (input["connect"] as? Bool==true || string(installed,"connect").isEmpty) {draft.install.insert("connect",at:0)}
        let t2=object(cfg,"t2med")
        if !recordRequested && ["keep","update"].contains(string(selections,"record")) && object(previous,"record")["enabled"] as? Bool==true && (string(t2,"target") != target || string(t2,"ca_file") != ca) {
            throw Failure("Bei geändertem T2med-Ziel Record zur Übernahme der Einstellungen auswählen.")
        }
        draft.request=["changes":changes]
        let configure=input["connect"] as? Bool==true || changes.contains{$0["enabled"] as? Bool==true}
        if configure {draft.request["t2med"]=try t2Request(input)}
        if !pins.isEmpty {
            guard !draft.removeConnect else {throw Failure("Keine Freigabe bei Entfernung von Connect.")}
            draft.request["pins"]=pins
            for pin in pins {draft.lines.append("Zertifikat freigeben · "+string(pin,"address")+" · SHA-256 "+string(pin,"sha256"))}
        }
        let result=try connect("--suite-plan",draft.request)
        draft.request["revision"]=result["revision"]
        if let fields=result["changes"] as? [String], !fields.isEmpty {
            draft.lines.append("Connect · "+fields.joined(separator:", "))
        }
        if configure {draft.lines.append("T2med · "+target+" · CDN "+String(input["cdn"] as? Int ?? 16570))}
        if !draft.removeConnect {draft.lines.append("kienzledoku:// mit Connect öffnen")}
    }
    if recordRequested {
        let previousConn=object(object(info,"record"),"connection")
        if string(previousConn,"mode")=="direct" { draft.lines.append("Bisherigen Direktbetrieb für dieses Konto auf Connect umstellen") }
        if !string(previousConn,"target").isEmpty && (string(previousConn,"target") != target || string(previousConn,"ca_file") != ca) {
            draft.lines.append("Abweichende Record-Verbindung dieses Kontos durch obiges T2med-Ziel und die gewählte CA ersetzen")
        }
        let url=string(input,"commander")
        guard let parts=URLComponents(string:url),["http","https"].contains(parts.scheme ?? ""), parts.host != nil, parts.port != nil, parts.user==nil, parts.password==nil, parts.query==nil, parts.fragment==nil, ["","/"].contains(parts.path) else {throw Failure("Commander-Adresse mit http:// oder https:// und Port angeben.")}
        draft.record=["target":target,"ca_file":ca,"commander":url]
        draft.lines.append("Record · Commander "+url)
        draft.lines.append("KienzleBench 1.4 mit Record einrichten")
    }
    for id in draft.install {
        let p=catalog[id]!,current=string(installed,id)
        if current.compare(p.version,options:.numeric) == .orderedDescending {throw Failure(p.name+" ist bereits neuer. Kein Downgrade.")}
        draft.lines.append((current.isEmpty ? "Installieren · " : current==p.version ? (matches(id,p) ? "Aktuell · ":"Reparieren oder aktualisieren · ") : "Aktualisieren · ")+p.name+" "+p.version)
    }
    for id in draft.remove {draft.lines.append("Entfernen · "+catalog[id]!.dest.path)}
    if recordRequested || updating.contains("record") || string(selections,"record")=="remove" {
        draft.legacy=legacy
        for item in legacy {
            draft.lines.append("Alte Record-App \(item.version) nach erfolgreicher Prüfung sichern und entfernen · "+item.url.path)
        }
        for path in paths where !legacy.contains(where:{$0.url==path}) {
            draft.lines.append("Keine eindeutig erkannte Altversion von Record. Bleibt erhalten · "+path.path)
        }
    }
    if draft.lines.isEmpty {throw Failure("Bitte eine Funktion oder Connect auswählen.")}
    draft.fingerprint=try digest(json(["input":input,"request":draft.request,"installed":installed,"lines":draft.lines,"legacy":draft.legacy.map{$0.identity}]))
    return draft
}
