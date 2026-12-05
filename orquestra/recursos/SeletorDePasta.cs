using System;
using System.Runtime.InteropServices;
public static class SeletorDePasta {
    [ComImport, Guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")]
    private class FileOpenDialog {}
    [ComImport, Guid("42f85136-db7e-439c-85f1-e4075d135fc8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IFileDialog {
        [PreserveSig] int Show(IntPtr parent);
        void SetFileTypes(uint quantidade, IntPtr tipos);
        void SetFileTypeIndex(uint indice);
        void GetFileTypeIndex(out uint indice);
        void Advise(IntPtr eventos, out uint cookie);
        void Unadvise(uint cookie);
        void SetOptions(uint opcoes);
        void GetOptions(out uint opcoes);
        void SetDefaultFolder(IShellItem item);
        void SetFolder(IShellItem item);
        void GetFolder(out IShellItem item);
        void GetCurrentSelection(out IShellItem item);
        void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string nome);
        void GetFileName([MarshalAs(UnmanagedType.LPWStr)] out string nome);
        void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string titulo);
        void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string rotulo);
        void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string rotulo);
        void GetResult(out IShellItem item);
    }
    [ComImport, Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IShellItem {
        void BindToHandler(IntPtr contexto, ref Guid manipulador, ref Guid interfaceId, out IntPtr resultado);
        void GetParent(out IShellItem pai);
        void GetDisplayName(uint tipo, [MarshalAs(UnmanagedType.LPWStr)] out string nome);
    }
    [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
    private static extern void SHCreateItemFromParsingName(string caminho, IntPtr contexto, ref Guid interfaceId, out IShellItem item);

    public static string Escolher(IntPtr dono, string inicial, string titulo) {
        IFileDialog dialogo = (IFileDialog)new FileOpenDialog();
        dialogo.SetOptions(0x20 | 0x40 | 0x800);
        dialogo.SetTitle(titulo);
        dialogo.SetOkButtonLabel("Selecionar pasta");
        if (!string.IsNullOrEmpty(inicial) && System.IO.Directory.Exists(inicial)) {
            Guid interfaceId = new Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE");
            IShellItem pasta;
            SHCreateItemFromParsingName(inicial, IntPtr.Zero, ref interfaceId, out pasta);
            dialogo.SetFolder(pasta);
        }
        if (dialogo.Show(dono) != 0) return "";
        IShellItem resultado;
        dialogo.GetResult(out resultado);
        string caminho;
        resultado.GetDisplayName(0x80058000, out caminho);
        return caminho;
    }
}
