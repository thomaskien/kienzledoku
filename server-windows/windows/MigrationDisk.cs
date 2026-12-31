// Loaded only during a Windows migration. All identity and security operations use
// the open file handle. Never reopen a desktop-supplied path with write access.
using System;
using System.IO;
using System.Text;
using System.ComponentModel;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

public static class KdDisk221 {
    [StructLayout(LayoutKind.Sequential)]
    struct Info {
        public uint attributes;
        public System.Runtime.InteropServices.ComTypes.FILETIME created, read, written;
        public uint volume, sizeHi, sizeLo, links, indexHi, indexLo;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct Privilege { public uint count, low, high, attributes; }
    [DllImport("kernel32.dll", SetLastError=true)]
    static extern bool GetFileInformationByHandle(SafeFileHandle h, out Info i);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern uint GetFinalPathNameByHandle(SafeFileHandle h,StringBuilder name,uint size,uint flags);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern SafeFileHandle CreateFile(string path,uint access,uint share,IntPtr security,uint mode,uint flags,IntPtr template);
    [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
    [DllImport("kernel32.dll")] static extern IntPtr LocalFree(IntPtr p);
    [DllImport("advapi32.dll",SetLastError=true)]
    static extern bool OpenProcessToken(IntPtr process,uint access,out SafeFileHandle token);
    [DllImport("advapi32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
    static extern bool LookupPrivilegeValue(string system,string name,out long luid);
    [DllImport("advapi32.dll",SetLastError=true)]
    static extern bool AdjustTokenPrivileges(SafeFileHandle token,bool disable,ref Privilege state,uint size,out Privilege old,out uint len);
    [DllImport("advapi32.dll",SetLastError=true,CharSet=CharSet.Unicode)]
    static extern bool ConvertStringSecurityDescriptorToSecurityDescriptor(string s,uint version,out IntPtr desc,IntPtr size);
    [DllImport("advapi32.dll",SetLastError=true)]
    static extern bool GetSecurityDescriptorOwner(IntPtr desc,out IntPtr owner,out bool inherited);
    [DllImport("advapi32.dll",SetLastError=true)]
    static extern bool GetSecurityDescriptorDacl(IntPtr desc,out bool present,out IntPtr acl,out bool inherited);
    [DllImport("advapi32.dll")]
    static extern uint SetSecurityInfo(SafeFileHandle h,uint type,uint flags,IntPtr owner,IntPtr group,IntPtr dacl,IntPtr sacl);

    static void Check(bool success) { if(!success) throw new Win32Exception(Marshal.GetLastWin32Error()); }
    static string Inspect(SafeFileHandle h,string path,bool directory) {
        Info i;
        Check(GetFileInformationByHandle(h,out i));
        var name=new StringBuilder(32768);
        uint n=GetFinalPathNameByHandle(h,name,32768,0);
        if(n==0 || n>=32768 || !String.Equals(name.ToString(),@"\\?\"+path,StringComparison.OrdinalIgnoreCase)
           || (i.attributes & 1024)!=0 || ((i.attributes & 16)!=0)!=directory || (!directory && i.links!=1))
            throw new IOException("WSL-Pfad ist verknüpft oder verweist auf eine andere Datei.");
        return String.Format("{0:X8}-{1:X8}{2:X8}-{3:X8}{4:X8}",i.volume,i.indexHi,i.indexLo,i.created.dwHighDateTime,i.created.dwLowDateTime);
    }
    public static string Identity(FileStream file,string path) {
        return Inspect(file.SafeFileHandle,path,false);
    }
    // Hold each parent against rename/delete until the transaction has ended.
    public static SafeFileHandle Pin(string path) {
        SafeFileHandle handle=CreateFile(path,128,3,IntPtr.Zero,3,0x02200000,IntPtr.Zero);
        try { Check(!handle.IsInvalid); Inspect(handle,path,true); return handle; }
        catch { handle.Dispose(); throw; }
    }
    public static FileStream OpenTarget(string path) {
        // GENERIC_READ, WRITE_OWNER and WRITE_DAC. Reject open writers and reparse points.
        SafeFileHandle handle=CreateFile(path,0x800C0000,0,IntPtr.Zero,3,0x00200000,IntPtr.Zero);
        try { Check(!handle.IsInvalid); Inspect(handle,path,false); return new FileStream(handle,FileAccess.Read); }
        catch { handle.Dispose(); throw; }
    }
    // SeRestorePrivilege is needed only while assigning the validated service SID.
    public static void Secure(FileStream file,string sid) {
        IntPtr desc=IntPtr.Zero,owner,acl;
        bool present,unused;
        string s="O:"+sid+"D:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FA;;;"+sid+")";
        Check(ConvertStringSecurityDescriptorToSecurityDescriptor(s,1,out desc,IntPtr.Zero));
        try {
            Check(GetSecurityDescriptorOwner(desc,out owner,out unused));
            Check(GetSecurityDescriptorDacl(desc,out present,out acl,out unused));
            if(!present || acl==IntPtr.Zero) throw new IOException("WSL-Zugriffsliste fehlt.");
            SafeFileHandle token;
            Check(OpenProcessToken(GetCurrentProcess(),40,out token));
            using(token) {
                long luid; uint len; Privilege old,ignored;
                Check(LookupPrivilegeValue(null,"SeRestorePrivilege",out luid));
                Privilege restore=new Privilege {count=1,low=(uint)luid,high=(uint)(luid>>32),attributes=2};
                uint bytes=(uint)Marshal.SizeOf(typeof(Privilege));
                Check(AdjustTokenPrivileges(token,false,ref restore,bytes,out old,out len));
                int err=Marshal.GetLastWin32Error();
                if(err!=0) throw new Win32Exception(err);
                try {
                    uint rc=SetSecurityInfo(file.SafeFileHandle,1,0x80000005,owner,IntPtr.Zero,acl,IntPtr.Zero);
                    if(rc!=0) throw new Win32Exception((int)rc);
                } finally { Check(AdjustTokenPrivileges(token,false,ref old,bytes,out ignored,out len)); }
            }
        } finally { LocalFree(desc); }
    }
}
