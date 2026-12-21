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
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("Music Searcher")]
[assembly: AssemblyProduct("Music Searcher")]
[assembly: AssemblyVersion("2.9.8.0")]
[assembly: AssemblyFileVersion("2.9.8.0")]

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
        public const uint JOB_OBJECT_LIMIT_BREAKAWAY_OK = 0x0800;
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
            info.BasicLimitInformation.LimitFlags = NativeMethods.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | NativeMethods.JOB_OBJECT_LIMIT_BREAKAWAY_OK;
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

    internal sealed class UpdateDownloadForm : Form
    {
        private readonly Label _titleLabel;
        private readonly Label _statusLabel;
        private readonly ProgressBar _progressBar;
        private readonly Button _cancelButton;
        public volatile bool Cancelled;

        public UpdateDownloadForm(string versionTag)
        {
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            ControlBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(430, 168);
            BackColor = Color.FromArgb(11, 12, 14);
            TopMost = true;
            ShowInTaskbar = true;
            Text = "Music Searcher 자동 업데이트";

            try
            {
                Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            }
            catch { }

            _titleLabel = new Label
            {
                Text = "MUSIC SEARCHER " + versionTag + " 업데이트",
                ForeColor = Color.FromArgb(1, 255, 149),
                Font = new Font("Segoe UI", 12.5f, FontStyle.Bold),
                AutoSize = false,
                TextAlign = ContentAlignment.MiddleCenter,
                Dock = DockStyle.Top,
                Height = 46,
                Padding = new Padding(0, 10, 0, 0)
            };

            _statusLabel = new Label
            {
                Text = "GitHub에서 최신 설치 파일을 다운로드 중입니다...",
                ForeColor = Color.FromArgb(203, 213, 225),
                Font = new Font("Malgun Gothic", 9.5f, FontStyle.Regular),
                AutoSize = false,
                TextAlign = ContentAlignment.MiddleCenter,
                Dock = DockStyle.Top,
                Height = 32
            };

            _progressBar = new ProgressBar
            {
                Style = ProgressBarStyle.Continuous,
                Minimum = 0,
                Maximum = 100,
                Value = 0,
                Height = 14,
                Width = 370,
                Left = 30,
                Top = 88
            };

            _cancelButton = new Button
            {
                Text = "취소",
                ForeColor = Color.FromArgb(226, 232, 240),
                BackColor = Color.FromArgb(30, 36, 48),
                FlatStyle = FlatStyle.Flat,
                Font = new Font("Malgun Gothic", 9.0f, FontStyle.Bold),
                Width = 96,
                Height = 30,
                Left = 167,
                Top = 120
            };
            _cancelButton.FlatAppearance.BorderColor = Color.FromArgb(56, 66, 82);
            _cancelButton.Click += (s, e) =>
            {
                Cancelled = true;
                _cancelButton.Enabled = false;
                _statusLabel.Text = "다운로드를 취소하는 중...";
            };

            Controls.Add(_cancelButton);
            Controls.Add(_progressBar);
            Controls.Add(_statusLabel);
            Controls.Add(_titleLabel);

            Paint += (s, e) =>
            {
                using (var pen = new Pen(Color.FromArgb(1, 255, 149), 2))
                {
                    e.Graphics.DrawRectangle(pen, 1, 1, ClientSize.Width - 2, ClientSize.Height - 2);
                }
            };
        }

        public void SetProgress(int percent, string statusText)
        {
            if (IsDisposed) return;
            if (InvokeRequired)
            {
                try { BeginInvoke(new Action<int, string>(SetProgress), percent, statusText); } catch { }
                return;
            }
            int clamped = Math.Max(0, Math.Min(100, percent));
            _progressBar.Value = clamped;
            _statusLabel.Text = statusText;
        }
    }

    internal sealed class ReleaseInfo
    {
        public string Version;
        public string TagName;
        public string DownloadUrl;
        public string AssetName;
    }

    internal static class Program
    {
        private const string MutexName = "Local\\MusicSearcherDesktopApp_v1";
        private const string GitHubLatestReleaseApi = "https://api.github.com/repos/Jovad-T/Music-Searcher/releases/latest";

        [STAThread]
        private static void Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            bool skipUpdate = false;
            if (args != null)
            {
                foreach (string a in args)
                {
                    if (string.Equals(a, "--skip-update", StringComparison.OrdinalIgnoreCase))
                    {
                        skipUpdate = true;
                        break;
                    }
                }
            }

            bool createdNew;
            using (var mutex = new Mutex(true, MutexName, out createdNew))
            {
                if (!createdNew)
                {
                    FocusExistingAppWindow();
                    return;
                }

                RunApp(skipUpdate);
            }
        }

        private static void RunApp(bool skipUpdate)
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

            // Check GitHub Releases for a newer version before launching Streamlit
            if (!skipUpdate && IsAutoUpdateEnabled())
            {
                if (TryAutoUpdateFromGitHub(baseDir, appPy))
                {
                    return;
                }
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

        private static bool IsBrowserProcess(uint pid)
        {
            try
            {
                using (var p = Process.GetProcessById((int)pid))
                {
                    string name = (p.ProcessName ?? "").ToLowerInvariant();
                    return name == "msedge" || name == "chrome" || name == "brave"
                        || name == "firefox" || name == "opera" || name == "vivaldi";
                }
            }
            catch
            {
                return false;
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
                if (!IsBrowserProcess(pid)) return true;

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

        private static bool IsAutoUpdateEnabled()
        {
            try
            {
                string settingsPath = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "MusicSearcher",
                    "data",
                    "settings.json");
                if (!File.Exists(settingsPath)) return true;
                string txt = File.ReadAllText(settingsPath, Encoding.UTF8);
                Match m = Regex.Match(txt, "\"auto_update\"\\s*:\\s*(true|false)", RegexOptions.IgnoreCase);
                if (m.Success)
                {
                    return string.Equals(m.Groups[1].Value, "true", StringComparison.OrdinalIgnoreCase);
                }
            }
            catch { }
            return true;
        }

        private static string GetCurrentVersionString(string appPyPath)
        {
            string best = "0.0.0";
            try
            {
                Version asmVer = Assembly.GetExecutingAssembly().GetName().Version;
                if (asmVer != null)
                {
                    best = string.Format("{0}.{1}.{2}", asmVer.Major, asmVer.Minor, Math.Max(0, asmVer.Build));
                }
            }
            catch { }

            try
            {
                if (File.Exists(appPyPath))
                {
                    string head = File.ReadAllText(appPyPath, Encoding.UTF8);
                    Match m = Regex.Match(head, "^\\s*APP_VERSION\\s*=\\s*[\"']([^\"']+)[\"']", RegexOptions.Multiline);
                    if (m.Success)
                    {
                        string pyVer = m.Groups[1].Value.Trim();
                        if (CompareSemVer(pyVer, best) > 0) best = pyVer;
                    }
                }
            }
            catch { }

            return best;
        }

        private static int[] ParseSemVer(string raw)
        {
            string s = (raw ?? "").Trim().TrimStart('v', 'V');
            Match m = Regex.Match(s, @"(\d+)(?:\.(\d+))?(?:\.(\d+))?");
            if (!m.Success) return new[] { 0, 0, 0 };
            int a = int.Parse(m.Groups[1].Value);
            int b = m.Groups[2].Success ? int.Parse(m.Groups[2].Value) : 0;
            int c = m.Groups[3].Success ? int.Parse(m.Groups[3].Value) : 0;
            return new[] { a, b, c };
        }

        private static int CompareSemVer(string left, string right)
        {
            int[] l = ParseSemVer(left);
            int[] r = ParseSemVer(right);
            for (int i = 0; i < 3; i++)
            {
                if (l[i] != r[i]) return l[i].CompareTo(r[i]);
            }
            return 0;
        }

        private static ReleaseInfo FetchLatestGitHubRelease(string currentVersion)
        {
            try
            {
                ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072 | SecurityProtocolType.Tls12;
                var req = (HttpWebRequest)WebRequest.Create(GitHubLatestReleaseApi);
                req.UserAgent = "MusicSearcher-Desktop/" + currentVersion;
                req.Accept = "application/vnd.github+json";
                req.Timeout = 4000;
                req.ReadWriteTimeout = 4000;

                string json;
                using (var resp = (HttpWebResponse)req.GetResponse())
                using (var sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
                {
                    json = sr.ReadToEnd();
                }

                Match tagMatch = Regex.Match(json, "\"tag_name\"\\s*:\\s*\"([^\"]+)\"");
                if (!tagMatch.Success) return null;
                string tagName = tagMatch.Groups[1].Value.Trim();
                string latestVer = tagName.TrimStart('v', 'V');

                // Find MusicSearcher-Setup-*.exe download URL in assets
                Match urlMatch = Regex.Match(
                    json,
                    "\"browser_download_url\"\\s*:\\s*\"(https://[^\"]*MusicSearcher-Setup-[^\"]+\\.exe)\"",
                    RegexOptions.IgnoreCase);
                if (!urlMatch.Success) return null;

                string dlUrl = urlMatch.Groups[1].Value;
                string assetName = Path.GetFileName(new Uri(dlUrl).AbsolutePath);
                if (string.IsNullOrEmpty(assetName)) assetName = "MusicSearcher-Setup-" + latestVer + ".exe";

                return new ReleaseInfo
                {
                    TagName = tagName,
                    Version = latestVer,
                    DownloadUrl = dlUrl,
                    AssetName = assetName
                };
            }
            catch
            {
                return null;
            }
        }

        private static bool TryAutoUpdateFromGitHub(string baseDir, string appPy)
        {
            string currentVer = GetCurrentVersionString(appPy);
            ReleaseInfo rel = FetchLatestGitHubRelease(currentVer);
            if (rel == null || CompareSemVer(rel.Version, currentVer) <= 0)
            {
                return false;
            }

            DialogResult ans = MessageBox.Show(
                string.Format(
                    "새로운 버전({0})이 GitHub에 출시되었습니다!\n(현재 버전: v{1})\n\n지금 자동으로 다운로드하고 업데이트하시겠습니까?\n(업데이트 설치 후 앱이 자동으로 다시 실행됩니다.)",
                    rel.TagName, currentVer),
                "Music Searcher 자동 업데이트",
                MessageBoxButtons.YesNo,
                MessageBoxIcon.Information);

            if (ans != DialogResult.Yes)
            {
                return false;
            }

            string updatesDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "MusicSearcher",
                "updates");
            Directory.CreateDirectory(updatesDir);

            string destExe = Path.Combine(updatesDir, rel.AssetName);
            string partExe = destExe + ".part";
            bool downloadOk = false;
            string downloadErr = null;

            UpdateDownloadForm dlForm = null;
            var formReady = new ManualResetEventSlim(false);
            var uiThread = new Thread(() =>
            {
                dlForm = new UpdateDownloadForm(rel.TagName);
                dlForm.Shown += (s, e) => formReady.Set();
                Application.Run(dlForm);
            });
            uiThread.SetApartmentState(ApartmentState.STA);
            uiThread.IsBackground = true;
            uiThread.Start();
            formReady.Wait(2000);

            try
            {
                if (File.Exists(partExe)) File.Delete(partExe);
                ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072 | SecurityProtocolType.Tls12;
                var req = (HttpWebRequest)WebRequest.Create(rel.DownloadUrl);
                req.UserAgent = "MusicSearcher-Desktop/" + currentVer;
                req.Timeout = 20000;
                req.ReadWriteTimeout = 30000;

                using (var resp = (HttpWebResponse)req.GetResponse())
                using (var netStream = resp.GetResponseStream())
                using (var fs = new FileStream(partExe, FileMode.Create, FileAccess.Write, FileShare.None))
                {
                    long totalBytes = resp.ContentLength;
                    byte[] buffer = new byte[65536];
                    long received = 0;
                    int lastPct = -1;
                    int read;
                    while ((read = netStream.Read(buffer, 0, buffer.Length)) > 0)
                    {
                        if (dlForm != null && dlForm.Cancelled)
                        {
                            throw new OperationCanceledException();
                        }
                        fs.Write(buffer, 0, read);
                        received += read;
                        if (totalBytes > 0)
                        {
                            int pct = (int)((received * 100L) / totalBytes);
                            if (pct != lastPct)
                            {
                                lastPct = pct;
                                string msg = string.Format(
                                    "다운로드 중... {0:0.1} MB / {1:0.1} MB ({2}%)",
                                    received / (1024.0 * 1024.0),
                                    totalBytes / (1024.0 * 1024.0),
                                    pct);
                                if (dlForm != null) dlForm.SetProgress(pct, msg);
                            }
                        }
                    }
                }

                var fi = new FileInfo(partExe);
                if (fi.Exists && fi.Length > 10L * 1024L * 1024L)
                {
                    if (File.Exists(destExe)) File.Delete(destExe);
                    File.Move(partExe, destExe);
                    downloadOk = true;
                }
                else
                {
                    downloadErr = "다운로드된 설치 파일이 손상되었거나 크기가 비정상적입니다.";
                }
            }
            catch (OperationCanceledException)
            {
                downloadErr = null;
                try { if (File.Exists(partExe)) File.Delete(partExe); } catch { }
            }
            catch (Exception ex)
            {
                downloadErr = ex.Message;
                try { if (File.Exists(partExe)) File.Delete(partExe); } catch { }
            }

            if (!downloadOk)
            {
                CloseFormSafe(dlForm);
                if (!string.IsNullOrEmpty(downloadErr))
                {
                    MessageBox.Show(
                        "자동 업데이트 다운로드에 실패해 기존 버전으로 실행합니다.\n원인: " + downloadErr,
                        "Music Searcher",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Warning);
                }
                return false;
            }

            if (dlForm != null) dlForm.SetProgress(100, "업데이트 설치를 시작합니다... 완료 후 자동 재실행됩니다.");
            Thread.Sleep(500);

            try
            {
                string defaultInstallDir = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "Programs",
                    "MusicSearcher");
                // Do not overwrite a git development working tree; install to standard Programs folder instead
                string targetInstallDir = Directory.Exists(Path.Combine(baseDir, ".git")) ? defaultInstallDir : baseDir;

                string psScriptPath = Path.Combine(Path.GetTempPath(), "ms_apply_update_" + Guid.NewGuid().ToString("N").Substring(0, 8) + ".ps1");
                string escSetup = destExe.Replace("'", "''");
                string escInst = targetInstallDir.Replace("'", "''");
                string psBody =
                    "Start-Sleep -Seconds 2\r\n" +
                    "$setup = '" + escSetup + "'\r\n" +
                    "$inst = '" + escInst + "'\r\n" +
                    "try {\r\n" +
                    "    Start-Process -FilePath $setup -ArgumentList \"/S /D=$inst\" -Wait\r\n" +
                    "    Start-Sleep -Seconds 1\r\n" +
                    "    $exe = Join-Path $inst 'MusicSearcher.exe'\r\n" +
                    "    if (Test-Path $exe) {\r\n" +
                    "        Start-Process -FilePath $exe -ArgumentList '--skip-update' -WorkingDirectory $inst\r\n" +
                    "    }\r\n" +
                    "} finally {\r\n" +
                    "    Remove-Item -Force -ErrorAction SilentlyContinue $setup\r\n" +
                    "    Remove-Item -Force -ErrorAction SilentlyContinue $PSCommandPath\r\n" +
                    "}\r\n";

                File.WriteAllText(psScriptPath, psBody, new UTF8Encoding(true));

                var updPsi = new ProcessStartInfo
                {
                    FileName = "powershell.exe",
                    Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"" + psScriptPath + "\"",
                    UseShellExecute = false,
                    CreateNoWindow = true
                };
                Process.Start(updPsi);
                CloseFormSafe(dlForm);
                return true;
            }
            catch (Exception ex)
            {
                CloseFormSafe(dlForm);
                MessageBox.Show(
                    "업데이트 설치 실행에 실패했습니다:\n" + ex.Message,
                    "Music Searcher",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Warning);
                return false;
            }
        }

        private static void CloseFormSafe(Form f)
        {
            if (f == null || f.IsDisposed) return;
            try
            {
                if (f.InvokeRequired)
                {
                    f.BeginInvoke(new Action(() =>
                    {
                        try { f.Close(); } catch { }
                    }));
                }
                else
                {
                    f.Close();
                }
            }
            catch { }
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
