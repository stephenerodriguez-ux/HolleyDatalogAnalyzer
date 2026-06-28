// DumpDecoded.cs
// Holley DLZ → DL format decoder using LegacyDatalogReader reflection.
// Usage: DumpDecoded.exe <input.dlz> <output.dl> [holley_datalog_dll_path]
//
// The third argument is optional. If omitted, the program searches standard
// Holley EFI Log Viewer install locations (Squirrel.Windows paths) for
// Holley.Efi.Datalog.dll.

using System;
using System.IO;
using System.Reflection;

class DumpDecoded
{
    static string[] SearchDirs()
    {
        string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string prog  = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
        string prog86 = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86);
        return new string[] {
            Path.Combine(local, "HolleyEfiLogViewer"),
            Path.Combine(prog,  "HolleyEfiLogViewer"),
            Path.Combine(prog86,"HolleyEfiLogViewer"),
        };
    }

    static string FindDll(string[] searchRoots)
    {
        foreach (string root in searchRoots)
        {
            if (!Directory.Exists(root)) continue;
            foreach (string f in Directory.GetFiles(root, "Holley.Efi.Datalog.dll", SearchOption.AllDirectories))
                return f;
        }
        return null;
    }

    static int Main(string[] args)
    {
        if (args.Length < 2)
        {
            Console.Error.WriteLine("Usage: DumpDecoded.exe <input.dlz> <output.dl> [holley_datalog_dll]");
            return 1;
        }

        string dlzPath = Path.GetFullPath(args[0]);
        string outPath = Path.GetFullPath(args[1]);
        string dllPath = (args.Length >= 3) ? args[2] : null;

        if (!File.Exists(dlzPath))
        {
            Console.Error.WriteLine("Input file not found: " + dlzPath);
            return 1;
        }

        if (dllPath == null)
            dllPath = FindDll(SearchDirs());

        if (dllPath == null || !File.Exists(dllPath))
        {
            Console.Error.WriteLine(
                "Holley.Efi.Datalog.dll not found. Install Holley EFI Log Viewer, or pass " +
                "the DLL path as the third argument.");
            return 2;
        }

        Assembly dataAsm;
        try { dataAsm = Assembly.LoadFrom(dllPath); }
        catch (Exception ex)
        {
            Console.Error.WriteLine("Failed to load DLL: " + ex.Message);
            return 1;
        }

        Type readerType = dataAsm.GetType("Holley.Efi.Datalog.IO.Legacy.LegacyDatalogReader");
        if (readerType == null)
        {
            Console.Error.WriteLine("LegacyDatalogReader type not found in DLL");
            return 1;
        }

        ConstructorInfo ctor = null;
        foreach (var c in readerType.GetConstructors(BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance))
        {
            var p = c.GetParameters();
            if (p.Length == 1 && p[0].ParameterType == typeof(string)) { ctor = c; break; }
        }
        if (ctor == null)
        {
            Console.Error.WriteLine("LegacyDatalogReader(string) constructor not found");
            return 1;
        }

        object reader;
        try { reader = ctor.Invoke(new object[] { dlzPath }); }
        catch (Exception ex)
        {
            Console.Error.WriteLine("LegacyDatalogReader constructor failed: " +
                (ex.InnerException != null ? ex.InnerException.Message : ex.Message));
            return 1;
        }

        FieldInfo streamField = null;
        for (Type t = readerType; t != null; t = t.BaseType)
        {
            streamField = t.GetField("_legacyDatalogStream",
                BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
            if (streamField != null) break;
        }
        if (streamField == null)
        {
            Console.Error.WriteLine("_legacyDatalogStream field not found");
            return 1;
        }

        MemoryStream ms = streamField.GetValue(reader) as MemoryStream;
        if (ms == null)
        {
            Console.Error.WriteLine("_legacyDatalogStream is null or not a MemoryStream");
            return 1;
        }

        byte[] decoded = ms.ToArray();
        File.WriteAllBytes(outPath, decoded);
        Console.WriteLine(decoded.Length.ToString());  // print byte count for Python to read
        return 0;
    }
}
