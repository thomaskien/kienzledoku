import Cocoa
import UniformTypeIdentifiers

let pendingProfile=profile.deletingLastPathComponent().appendingPathComponent("Auswahl-Mac-2.1.json")
let profileFormat="kienzledoku-macos-2.1"
let badProfile=Failure("Ungültiges Profil. Bitte nur Mac-Profile der Reihen 2.1 und 2.2 und Adressen ohne Zugangsdaten verwenden.")
func profileURL(_ url:String,_ id:String)throws->String {
    if url.isEmpty {return ""}
    guard url.count<=512,!url.contains(where:{"%\\@?#".contains($0) || !$0.isASCII || $0.isWhitespace}),
          let c=URLComponents(string:url), let host=c.host,!host.isEmpty,
          host.range(of:#"^[A-Za-z0-9.\[\]:-]+$"#,options:.regularExpression) != nil,
          (c.scheme=="https" || (id=="record" && c.scheme=="http")), c.user==nil,c.password==nil,
          !url.hasSuffix(":"),(1...65535).contains(c.port ?? 443),
          (id=="target" ? ["/aps/fhir/api/r4","/aps/fhir/api/r4/"]:["","/"]).contains(c.path)
    else {throw badProfile}
    return url
}
// Reconstruct from allow-listed scalars. No passthrough objects or cleanup
// instructions, even for on-device recovery.
func safeProfile(_ input:Obj,local:Bool=false)throws->Obj {
    let choice=object(input,"selection"),urls=object(input,"urls")
    var selected=[String:String](), addresses=[String:String]()
    for id in order+["sumup","datenpflege"] {
        let mode=string(choice,id)
        if ["off","remove","keep",""].contains(mode) {continue}
        if mode=="update" && !local {continue}
        guard (order.contains(id) && (mode=="local" || (local && mode=="update"))) ||
              (mode=="server" && ["ocr","befundwand","sumup","datenpflege"].contains(id)) else {throw badProfile}
        selected[id]=mode
        if mode=="server" || (id=="record" && mode=="local") {
            addresses[id]=try profileURL(string(urls,id),id)
        }
    }
    guard let port=input["cdn"] as? Int,(1...65535).contains(port) else {throw badProfile}
    return ["format":profileFormat,"selection":selected,"urls":addresses,"target":try profileURL(string(input,"target"),"target"),"cdn":port]
}
func loadProfile(_ file:URL,local:Bool=false)throws->Obj {
    let stat=try fm.attributesOfItem(atPath:file.path)
    guard stat[.type] as? FileAttributeType == .typeRegular,(stat[.size] as? NSNumber)?.intValue ?? Int.max <= 16384 else {throw badProfile}
    let raw=try read(Data(contentsOf:file))
    let safe=try safeProfile(raw,local:local)
    guard try json(raw)==json(safe) else {throw badProfile}
    return safe
}
func remember(_ input:Obj)throws {
    let selection=object(input,"selection")
    if selection.values.contains(where:{["remove","off"].contains($0 as? String ?? "")}) || input["retireManager"] as? Bool==true {return}
    let value=try safeProfile(input,local:true)
    guard !object(value,"selection").isEmpty else {return}
    try fm.createDirectory(at:pendingProfile.deletingLastPathComponent(),withIntermediateDirectories:true,attributes:[.posixPermissions:0o700])
    try json(value).write(to:pendingProfile,options:.atomic)
    try fm.setAttributes([.posixPermissions:0o600],ofItemAtPath:pendingProfile.path)
}
func profileDialog(_ action:String,_ input:Obj)throws->Obj {
    if action=="import" {
        let panel=NSOpenPanel()
        panel.allowedContentTypes=[.json]
        panel.allowsMultipleSelection=false
        guard panel.runModal() == .OK,let url=panel.url else {return ["cancelled":true]}
        return ["imported":try loadProfile(url)]
    }
    let data=try json(safeProfile(input))
    let panel=NSSavePanel()
    panel.allowedContentTypes=[.json]
    panel.nameFieldStringValue="KienzleDoku-Arbeitsplatz-2.2.3.json"
    guard panel.runModal() == .OK,let url=panel.url else {return ["cancelled":true]}
    try data.write(to:url,options:.atomic)
    return ["saved":true]
}
