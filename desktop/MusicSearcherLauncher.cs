using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("Music Searcher")]
[assembly: AssemblyProduct("Music Searcher")]
[assembly: AssemblyVersion("2.9.3.0")]
[assembly: AssemblyFileVersion("2.9.3.0")]

namespace MusicSearcherLauncher
{
    internal static class NativeMethods
    {
        public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

        [DllImport("user32.dll")]
        public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        public static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);

        [DllImport("user32.dll")]
        public static extern bool IsWindowVisible(IntPtr hWnd);

        [DllImport("user32.dll")]
        public static extern bool IsIconic(IntPtr hWnd);

        [DllImport("user32.dll")]
        public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

        [DllImport("user32.dll")]
        public static extern bool SetForegroundWindow(IntPtr hWnd);

        [DllImport("user32.dll")]
        public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

        public const int SW_RESTORE = 9;

        // Job Object API to ensure child Streamlit server always terminates when launcher exits
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        public static extern IntPtr CreateJobObject(IntPtr lpJobAttributes, string lpName);

        [DllImport("kernel32.dll")]
        public static extern bool SetInformationJobObject(
            IntPtr hJob,
            int JobObjectInfoClass,
            IntPtr lpJobObjectInfo,
            uint cbJobObjectInfoLength);

        [DllImport("kernel32.dll")]
        public static extern bool AssignProcessToJobObject(IntPtr hJob, IntPtr hProcess);

        [DllImport("kernel32.dll")]
        public static extern bool CloseHandle(IntPtr hObject);

        public const int JobObjectExtendedLimitInformation = 9;
        public const uint JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000;

        [StructLayout(LayoutKind.Sequential)]
        public struct JOBOBJECT_BASIC_LIMIT_INFORMATION
        {
            public long PerProcessUserTimeLimit;
            public long PerJobUserTimeLimit;
            public uint LimitFlags;
            public UIntPtr MinimumWorkingSetSize;
            public UIntPtr MaximumWorkingSetSize;
            public uint ActiveProcessLimit;
            public UIntPtr Affinity;
            public uint PriorityClass;
            public uint SchedulingClass;
        }

        [StructLayout(LayoutKind.Sequential)]
        public struct IO_COUNTERS
        {
            public ulong ReadOperationCount;
            public ulong WriteOperationCount;
            public ulong OtherOperationCount;
            public ulong ReadTransferCount;
            public ulong WriteTransferCount;
            public ulong OtherTransferCount;
        }

        [StructLayout(LayoutKind.Sequential)]
        public struct JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        {
            public JOBOBJECT_BASIC_LIMIT_INFORMATION BasicLimitInformation;
            public IO_COUNTERS IoInfo;
            public UIntPtr ProcessMemoryLimit;
            public UIntPtr JobMemoryLimit;
            public UIntPtr PeakProcessMemoryUsed;
            public UIntPtr PeakJobMemoryUsed;
        }
    }

    internal sealed class JobHandle : IDisposable
    {
        private IntPtr _handle;

        public JobHandle()
        {
            _handle = NativeMethods.CreateJobObject(IntPtr.Zero, null);
            if (_handle == IntPtr.Zero) return;

            var info = new NativeMethods.JOBOBJECT_EXTENDED_LIMIT_INFORMATION();
            info.BasicLimitInformation.LimitFlags = NativeMethods.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
            int length = Marshal.SizeOf(typeof(NativeMethods.JOBOBJECT_EXTENDED_LIMIT_INFORMATION));
            IntPtr ptr = Marshal.AllocHGlobal(length);
            try
            {
                Marshal.StructureToPtr(info, ptr, false);
                NativeMethods.SetInformationJobObject(
                    _handle,
                    NativeMethods.JobObjectExtendedLimitInformation,
                    ptr,
                    (uint)length);
            }
            finally
            {
                Marshal.FreeHGlobal(ptr);
            }
        }

        public void AddProcess(Process process)
        {
            if (_handle != IntPtr.Zero && process != null && !process.HasExited)
            {
                try
                {
                    NativeMethods.AssignProcessToJobObject(_handle, process.Handle);
                }
                catch { }
            }
        }

        public void Dispose()
        {
            if (_handle != IntPtr.Zero)
            {
                NativeMethods.CloseHandle(_handle);
                _handle = IntPtr.Zero;
            }
        }
    }

    internal sealed class SplashForm : Form
    {
        private readonly Label _statusLabel;

        public SplashForm()
        {
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(360, 136);
            BackColor = Color.FromArgb(11, 12, 14);
            TopMost = true;
            ShowInTaskbar = true;
            Text = "Music Searcher Starting";

            try
            {
                Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            }
            catch { }

            var titleLabel = new Label
            {
                Text = "MUSIC SEARCHER",
                ForeColor = Color.FromArgb(1, 255, 149),
                Font = new Font("Segoe UI", 15.5f, FontStyle.Bold),
                AutoSize = false,
                TextAlign = ContentAlignment.MiddleCenter,
                Dock = DockStyle.Top,
                Height = 56,
                Padding = new Padding(0, 14, 0, 0)
            };

            _statusLabel = new Label
            {
                Text = "프로 DJ 엔진을 시작하는 중입니다...",
                ForeColor = Color.FromArgb(203, 213, 225),
                Font = new Font("Malgun Gothic", 9.5f, FontStyle.Regular),
                AutoSize = false,
                TextAlign = ContentAlignment.MiddleCenter,
                Dock = DockStyle.Top,
                Height = 32
            };

            var bar = new ProgressBar
            {
                Style = ProgressBarStyle.Marquee,
                MarqueeAnimationSpeed = 28,
                Height = 8,
                Width = 280,
                Left = 40,
                Top = 102
            };

            Controls.Add(bar);
            Controls.Add(_statusLabel);
            Controls.Add(titleLabel);

            Paint += (s, e) =>
            {
                using (var pen = new Pen(Color.FromArgb(1, 255, 149), 2))
                {
                    e.Graphics.DrawRectangle(pen, 1, 1, ClientSize.Width - 2, ClientSize.Height - 2);
                }
            };
        }

        public void SetStatus(string text)
        {
            if (IsDisposed) return;
            if (InvokeRequired)
            {
                try { BeginInvoke(new Action<string>(SetStatus), text); } catch { }
            }
            else
            {
                _statusLabel.Text = text;
            }
        }
    }

    internal static class Program
    {
        private const string MutexName = "Local\\MusicSearcherDesktopApp_v1";

        [STAThread]
        private static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            bool createdNew;
            using (var mutex = new Mutex(true, MutexName, out createdNew))
            {
                if (!createdNew)
                {
                    FocusExistingAppWindow();
                    return;
                }

                RunApp();
            }
        }

        private static void RunApp()
        {
            string baseDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
            string appPy = Path.Combine(baseDir, "app.py");
            if (!File.Exists(appPy))
            {
                MessageBox.Show(
                    "app.py 파일을 찾을 수 없습니다.\n경로: " + appPy,
                    "Music Searcher",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error);
                return;
            }

            string pythonExe = FindPythonExecutable(baseDir);
            if (string.IsNullOrEmpty(pythonExe))
            {
                MessageBox.Show(
                    "Python 실행 파일을 찾을 수 없습니다.\nPython 3.10 이상이 설치되어 있는지 확인해주세요.",
                    "Music Searcher",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error);
                return;
            }

            int port = FindAvailablePort(8501);
            EnsureStreamlitCredentials();
            string appUrl = "http://localhost:" + port;
            string healthUrl = "http://127.0.0.1:" + port + "/_stcore/health";

            SplashForm splash = null;
            var splashReady = new ManualResetEventSlim(false);
            var uiThread = new Thread(() =>
            {
                splash = new SplashForm();
                splash.Shown += (s, e) => splashReady.Set();
                Application.Run(splash);
            });
            uiThread.SetApartmentState(ApartmentState.STA);
            uiThread.IsBackground = true;
            uiThread.Start();
            splashReady.Wait(2000);

            var stderrLines = new Queue<string>();
            object logLock = new object();

            using (var job = new JobHandle())
            {
                Process streamlitProc = null;
                object procLock = new object();
                bool shuttingDown = false;
                try
                {
                    streamlitProc = StartStreamlitProcess(pythonExe, appPy, baseDir, port, job, stderrLines, logLock);

                    if (!WaitForServerHealthy(healthUrl, streamlitProc, TimeSpan.FromSeconds(45)))
                    {
                        CloseSplash(splash);
                        string logTail;
                        lock (logLock) { logTail = string.Join(Environment.NewLine, stderrLines.ToArray()); }
                        MessageBox.Show(
                            "Music Searcher 서버를 시작하지 못했습니다.\n\n" + (string.IsNullOrWhiteSpace(logTail) ? "응답 시간이 초과되었습니다." : logTail),
                            "Music Searcher",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Error);
                        return;
                    }

                    // Background watchdog: auto-restart Streamlit on the same port if it crashes or freezes
                    var watchdog = new Thread(() =>
                    {
                        int restarts = 0;
                        int healthFails = 0;
                        int tickCount = 0;
                        while (true)
                        {
                            Thread.Sleep(2000);
                            tickCount++;
                            bool needRestart = false;
                            Process oldToKill = null;
                            lock (procLock)
                            {
                                if (shuttingDown) break;
                                if (streamlitProc == null || streamlitProc.HasExited)
                                {
                                    needRestart = true;
                                }
                            }
                            if (!needRestart && tickCount % 3 == 0)
                            {
                                if (IsServerHealthyOnce(healthUrl))
                                {
                                    healthFails = 0;
                                }
                                else
                                {
                                    healthFails++;
                                    if (healthFails >= 4)
                                    {
                                        needRestart = true;
                                        lock (procLock) { oldToKill = streamlitProc; }
                                    }
                                }
                            }
                            if (needRestart && restarts < 15)
                            {
                                restarts++;
                                healthFails = 0;
                                try
                                {
                                    if (oldToKill != null) KillProcessTree(oldToKill);
                                    Process nextProc = StartStreamlitProcess(pythonExe, appPy, baseDir, port, job, stderrLines, logLock);
                                    lock (procLock)
                                    {
                                        if (shuttingDown)
                                        {
                                            KillProcessTree(nextProc);
                                            break;
                                        }
                                        streamlitProc = nextProc;
                                    }
                                    WaitForServerHealthy(healthUrl, nextProc, TimeSpan.FromSeconds(25));
                                }
                                catch
                                {
                                    Thread.Sleep(2000);
                                }
                            }
                        }
                    });
                    watchdog.IsBackground = true;
                    watchdog.Start();

                    if (splash != null) splash.SetStatus("앱 창을 여는 중입니다...");

                    string browserExe = FindChromiumBrowser();
                    if (!string.IsNullOrEmpty(browserExe))
                    {
                        string profileDir = Path.Combine(
                            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                            "MusicSearcher",
                            "AppWindowProfile");
                        Directory.CreateDirectory(profileDir);

                        var bPsi = new ProcessStartInfo
                        {
                            FileName = browserExe,
                            Arguments = string.Format(
                                "--app=\"{0}\" --user-data-dir=\"{1}\" --start-maximized --no-first-run --no-default-browser-check --no-service-autorun --disable-background-mode --disable-background-timer-throttling --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --disable-features=msEdgeSidebarV2,msEdgeSleepingTabs",
                                appUrl, profileDir),
                            UseShellExecute = false
                        };

                        using (var browserProc = Process.Start(bPsi))
                        {
                            // Wait until the Music Searcher window becomes visible, then hide splash
                            WaitForAppWindowVisible(port, TimeSpan.FromSeconds(12));
                            CloseSplash(splash);

                            if (browserProc != null)
                            {
                                browserProc.WaitForExit();
                            }

                            // Edge/Chrome often hands off to an existing process or briefly changes title on F5 reload.
                            // Keep Streamlit alive until no Music Searcher / localhost:port window exists for 4 full seconds.
                            int consecutiveMisses = 0;
                            while (consecutiveMisses < 8)
                            {
                                Thread.Sleep(500);
                                if (HasMusicSearcherWindow(port))
                                {
                                    consecutiveMisses = 0;
                                }
                                else
                                {
                                    consecutiveMisses++;
                                }
                            }
                        }
                    }
                    else
                    {
                        CloseSplash(splash);
                        Process.Start(new ProcessStartInfo { FileName = appUrl, UseShellExecute = true });
                        MessageBox.Show(
                            "Edge/Chrome을 찾지 못해 기본 브라우저로 열었습니다.\n이 확인 창을 닫으면 백그라운드 서버가 종료됩니다.",
                            "Music Searcher",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Information);
                    }
                }
                catch (Exception ex)
                {
                    CloseSplash(splash);
                    MessageBox.Show(
                        "실행 중 오류가 발생했습니다:\n" + ex.Message,
                        "Music Searcher",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Error);
                }
                finally
                {
                    Process procToKill;
                    lock (procLock)
                    {
                        shuttingDown = true;
                        procToKill = streamlitProc;
                        streamlitProc = null;
                    }
                    CloseSplash(splash);
                    KillProcessTree(procToKill);
                }
            }
        }

        private static Process StartStreamlitProcess(
            string pythonExe,
            string appPy,
            string baseDir,
            int port,
            JobHandle job,
            Queue<string> stderrLines,
            object logLock)
        {
            var psi = new ProcessStartInfo
            {
                FileName = pythonExe,
                Arguments = string.Format(
                    "-m streamlit run \"{0}\" --server.port {1} --server.address localhost --server.headless true --server.fileWatcherType none --server.maxUploadSize 1024 --server.websocketPingInterval 25 --server.disconnectedSessionTTL 3600 --browser.gatherUsageStats false --global.developmentMode false",
                    appPy, port),
                WorkingDirectory = baseDir,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardInput = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8,
                StandardErrorEncoding = Encoding.UTF8
            };
            psi.EnvironmentVariables["MUSIC_SEARCHER_DESKTOP"] = "1";
            psi.EnvironmentVariables["PYTHONUTF8"] = "1";
            psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";

            string bundledRuntime = Path.Combine(baseDir, "runtime");
            string bundledBin = Path.Combine(baseDir, "bin");
            var extraPathDirs = new List<string>();
            if (Directory.Exists(bundledBin)) extraPathDirs.Add(bundledBin);
            if (Directory.Exists(bundledRuntime))
            {
                extraPathDirs.Add(bundledRuntime);
                string bundledScripts = Path.Combine(bundledRuntime, "Scripts");
                if (Directory.Exists(bundledScripts)) extraPathDirs.Add(bundledScripts);
                psi.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
            }
            if (extraPathDirs.Count > 0)
            {
                string currentPath = psi.EnvironmentVariables["PATH"] ?? Environment.GetEnvironmentVariable("PATH") ?? "";
                psi.EnvironmentVariables["PATH"] = string.Join(";", extraPathDirs.ToArray()) + ";" + currentPath;
            }

            var proc = new Process { StartInfo = psi };
            proc.OutputDataReceived += (s, e) => { };
            proc.ErrorDataReceived += (s, e) =>
            {
                if (!string.IsNullOrEmpty(e.Data))
                {
                    lock (logLock)
                    {
                        stderrLines.Enqueue(e.Data);
                        while (stderrLines.Count > 30) stderrLines.Dequeue();
                    }
                }
            };

            proc.Start();
            job.AddProcess(proc);
            try { proc.StandardInput.Close(); } catch { }
            proc.BeginOutputReadLine();
            proc.BeginErrorReadLine();
            return proc;
        }

        private static void CloseSplash(SplashForm splash)
        {
            if (splash == null || splash.IsDisposed) return;
            try
            {
                if (splash.InvokeRequired)
                {
                    splash.BeginInvoke(new Action(() =>
                    {
                        try { splash.Close(); } catch { }
                    }));
                }
                else
                {
                    splash.Close();
                }
            }
            catch { }
        }

        private static bool IsServerHealthyOnce(string healthUrl)
        {
            try
            {
                var req = (HttpWebRequest)WebRequest.Create(healthUrl);
                req.Timeout = 1500;
                req.ReadWriteTimeout = 1500;
                req.Proxy = null;
                using (var resp = (HttpWebResponse)req.GetResponse())
                {
                    return resp.StatusCode == HttpStatusCode.OK;
                }
            }
            catch
            {
                return false;
            }
        }

        private static bool WaitForServerHealthy(string healthUrl, Process proc, TimeSpan timeout)
        {
            var deadline = DateTime.UtcNow + timeout;
            while (DateTime.UtcNow < deadline)
            {
                if (proc.HasExited) return false;
                try
                {
                    var req = (HttpWebRequest)WebRequest.Create(healthUrl);
                    req.Timeout = 800;
                    req.ReadWriteTimeout = 800;
                    req.Proxy = null;
                    using (var resp = (HttpWebResponse)req.GetResponse())
                    {
                        if (resp.StatusCode == HttpStatusCode.OK) return true;
                    }
                }
                catch { }
                Thread.Sleep(200);
            }
            return false;
        }

        private static void EnsureStreamlitCredentials()
        {
            try
            {
                string userProfile = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                if (string.IsNullOrEmpty(userProfile)) return;
                string stDir = Path.Combine(userProfile, ".streamlit");
                string credFile = Path.Combine(stDir, "credentials.toml");
                if (!File.Exists(credFile))
                {
                    Directory.CreateDirectory(stDir);
                    File.WriteAllText(credFile, "[general]\nemail = \"\"\n", new UTF8Encoding(false));
                }
            }
            catch { }
        }

        private static int FindAvailablePort(int preferred)
        {
            for (int p = preferred; p < preferred + 100; p++)
            {
                if (IsPortFree(p)) return p;
            }
            var listener = new TcpListener(IPAddress.Loopback, 0);
            listener.Start();
            int assigned = ((IPEndPoint)listener.LocalEndpoint).Port;
            listener.Stop();
            return assigned;
        }

        private static bool IsPortFree(int port)
        {
            // 1. Check all active TCP listeners (IPv4 0.0.0.0 / 127.0.0.1 AND IPv6 :: / ::1)
            try
            {
                var endpoints = IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpListeners();
                foreach (var ep in endpoints)
                {
                    if (ep.Port == port) return false;
                }
            }
            catch { }

            // 2. Verify IPv4 loopback bind
            TcpListener v4Listener = null;
            try
            {
                v4Listener = new TcpListener(IPAddress.Loopback, port);
                v4Listener.ExclusiveAddressUse = true;
                v4Listener.Start();
            }
            catch
            {
                return false;
            }
            finally
            {
                if (v4Listener != null) { try { v4Listener.Stop(); } catch { } }
            }

            // 3. Verify IPv6 loopback bind when OS supports IPv6 (Windows resolves localhost to ::1 first)
            if (Socket.OSSupportsIPv6)
            {
                TcpListener v6Listener = null;
                try
                {
                    v6Listener = new TcpListener(IPAddress.IPv6Loopback, port);
                    v6Listener.ExclusiveAddressUse = true;
                    v6Listener.Start();
                }
                catch
                {
                    return false;
                }
                finally
                {
                    if (v6Listener != null) { try { v6Listener.Stop(); } catch { } }
                }
            }

            return true;
        }

        private static string FindPythonExecutable(string baseDir)
        {
            var candidates = new List<string>
            {
                Path.Combine(baseDir, "runtime", "python.exe"),
                Path.Combine(baseDir, ".venv", "Scripts", "python.exe"),
                Path.Combine(baseDir, "venv", "Scripts", "python.exe")
            };

            string pathEnv = Environment.GetEnvironmentVariable("PATH") ?? "";
            foreach (string rawDir in pathEnv.Split(';'))
            {
                string dir = rawDir.Trim();
                if (string.IsNullOrEmpty(dir)) continue;
                if (dir.IndexOf("WindowsApps", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                candidates.Add(Path.Combine(dir, "python.exe"));
            }

            string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            foreach (string ver in new[] { "Python313", "Python312", "Python311", "Python310" })
            {
                candidates.Add(Path.Combine(localAppData, "Programs", "Python", ver, "python.exe"));
            }

            foreach (string path in candidates)
            {
                if (File.Exists(path)) return path;
            }
            return null;
        }

        private static string FindChromiumBrowser()
        {
            string pf86 = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86);
            string pf = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
            string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);

            var candidates = new[]
            {
                Path.Combine(pf86, "Microsoft", "Edge", "Application", "msedge.exe"),
                Path.Combine(pf, "Microsoft", "Edge", "Application", "msedge.exe"),
                Path.Combine(pf, "Google", "Chrome", "Application", "chrome.exe"),
                Path.Combine(pf86, "Google", "Chrome", "Application", "chrome.exe"),
                Path.Combine(localAppData, "Google", "Chrome", "Application", "chrome.exe")
            };

            foreach (string path in candidates)
            {
                if (File.Exists(path)) return path;
            }
            return null;
        }

        private static bool HasMusicSearcherWindow(int port)
        {
            return FindMusicSearcherWindow(port) != IntPtr.Zero;
        }

        private static void WaitForAppWindowVisible(int port, TimeSpan timeout)
        {
            var deadline = DateTime.UtcNow + timeout;
            while (DateTime.UtcNow < deadline)
            {
                if (FindMusicSearcherWindow(port) != IntPtr.Zero)
                {
                    Thread.Sleep(250);
                    return;
                }
                Thread.Sleep(150);
            }
        }

        private static IntPtr FindMusicSearcherWindow(int port = 0)
        {
            IntPtr found = IntPtr.Zero;
            uint myPid = (uint)Process.GetCurrentProcess().Id;
            string portHint1 = port > 0 ? ("localhost:" + port) : "";
            string portHint2 = port > 0 ? ("127.0.0.1:" + port) : "";

            NativeMethods.EnumWindows((hWnd, lParam) =>
            {
                if (!NativeMethods.IsWindowVisible(hWnd)) return true;
                uint pid;
                NativeMethods.GetWindowThreadProcessId(hWnd, out pid);
                if (pid == myPid) return true;

                var sb = new StringBuilder(256);
                NativeMethods.GetWindowText(hWnd, sb, sb.Capacity);
                string title = sb.ToString();
                if (title.IndexOf("Music Searcher", StringComparison.OrdinalIgnoreCase) >= 0 ||
                    (!string.IsNullOrEmpty(portHint1) && title.IndexOf(portHint1, StringComparison.OrdinalIgnoreCase) >= 0) ||
                    (!string.IsNullOrEmpty(portHint2) && title.IndexOf(portHint2, StringComparison.OrdinalIgnoreCase) >= 0))
                {
                    found = hWnd;
                    return false;
                }
                return true;
            }, IntPtr.Zero);

            return found;
        }

        private static void FocusExistingAppWindow()
        {
            IntPtr hWnd = FindMusicSearcherWindow();
            if (hWnd != IntPtr.Zero)
            {
                if (NativeMethods.IsIconic(hWnd))
                {
                    NativeMethods.ShowWindow(hWnd, NativeMethods.SW_RESTORE);
                }
                NativeMethods.SetForegroundWindow(hWnd);
            }
        }

        private static void KillProcessTree(Process proc)
        {
            if (proc == null) return;
            try
            {
                if (!proc.HasExited)
                {
                    var killer = new ProcessStartInfo
                    {
                        FileName = "taskkill.exe",
                        Arguments = "/PID " + proc.Id + " /T /F",
                        UseShellExecute = false,
                        CreateNoWindow = true
                    };
                    using (var kp = Process.Start(killer))
                    {
                        if (kp != null) kp.WaitForExit(3000);
                    }
                }
            }
            catch { }
            finally
            {
                try { proc.Dispose(); } catch { }
            }
        }
    }
}
