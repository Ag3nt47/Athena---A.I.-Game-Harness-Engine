using System;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using UnityEngine;

namespace Athena.PracticeRange
{
    public sealed class EvidenceWriter : MonoBehaviour
    {
        private StreamWriter truthWriter;
        private StreamWriter resultWriter;
        private UdpClient udp;
        private IPEndPoint truthEndpoint;

        public string RunDirectory { get; private set; }
        public string FramesDirectory { get; private set; }

        public void Initialize(CommandLineOptions options)
        {
            string runId = DateTime.UtcNow.ToString("yyyyMMddTHHmmssfffZ", CultureInfo.InvariantCulture)
                + "-seed" + options.Seed.ToString(CultureInfo.InvariantCulture);
            string outputRoot = string.IsNullOrWhiteSpace(options.OutputDirectory)
                ? Path.Combine(Application.persistentDataPath, "PracticeRangeRuns")
                : options.OutputDirectory;
            RunDirectory = Path.Combine(outputRoot, runId);
            FramesDirectory = Path.Combine(RunDirectory, "frames");
            Directory.CreateDirectory(RunDirectory);
            if (options.CaptureFrames)
            {
                Directory.CreateDirectory(FramesDirectory);
            }

            truthWriter = NewJsonLinesWriter(Path.Combine(RunDirectory, "truth.jsonl"));
            resultWriter = NewJsonLinesWriter(Path.Combine(RunDirectory, "results.jsonl"));
            if (options.TruthPort > 0)
            {
                udp = new UdpClient(AddressFamily.InterNetwork);
                truthEndpoint = new IPEndPoint(IPAddress.Loopback, options.TruthPort);
            }

            string metadata = "{"
                + "\"format_version\":1,"
                + "\"created_utc\":" + JsonString(DateTime.UtcNow.ToString("O", CultureInfo.InvariantCulture)) + ","
                + "\"seed\":" + options.Seed.ToString(CultureInfo.InvariantCulture) + ","
                + "\"drill\":" + JsonString(options.DrillName) + ","
                + "\"truth_hz\":30,"
                + "\"frame_hz\":" + (options.CaptureFrames ? options.FrameRate : 0).ToString(CultureInfo.InvariantCulture)
                + "}";
            AtomicWrite(Path.Combine(RunDirectory, "run.json"), metadata + "\n");
        }

        public void WriteHudLayout(string json)
        {
            AtomicWrite(Path.Combine(RunDirectory, "hud_layout.json"), json + "\n");
        }

        public void AppendTruth(string json)
        {
            if (truthWriter == null)
            {
                return;
            }
            truthWriter.WriteLine(json);
            truthWriter.Flush();
            if (udp != null && truthEndpoint != null)
            {
                try
                {
                    byte[] line = Encoding.UTF8.GetBytes(json + "\n");
                    udp.Send(line, line.Length, truthEndpoint);
                }
                catch (SocketException error)
                {
                    Debug.LogWarning("Practice truth UDP send failed: " + error.Message);
                }
            }
        }

        public void AppendResult(DrillResult result)
        {
            if (resultWriter == null)
            {
                return;
            }
            resultWriter.WriteLine(result.ToJson());
            resultWriter.Flush();
        }

        public void Close()
        {
            if (truthWriter != null)
            {
                truthWriter.Dispose();
                truthWriter = null;
            }
            if (resultWriter != null)
            {
                resultWriter.Dispose();
                resultWriter = null;
            }
            if (udp != null)
            {
                udp.Dispose();
                udp = null;
            }
        }

        private static StreamWriter NewJsonLinesWriter(string path)
        {
            FileStream stream = new FileStream(path, FileMode.Create, FileAccess.Write, FileShare.Read);
            return new StreamWriter(stream, new UTF8Encoding(false));
        }

        private static void AtomicWrite(string path, string text)
        {
            string temporary = path + ".tmp";
            File.WriteAllText(temporary, text, new UTF8Encoding(false));
            if (File.Exists(path))
            {
                File.Delete(path);
            }
            File.Move(temporary, path);
        }

        public static string JsonString(string value)
        {
            if (value == null)
            {
                return "null";
            }
            StringBuilder escaped = new StringBuilder(value.Length + 2);
            escaped.Append('"');
            foreach (char character in value)
            {
                switch (character)
                {
                    case '"': escaped.Append("\\\""); break;
                    case '\\': escaped.Append("\\\\"); break;
                    case '\n': escaped.Append("\\n"); break;
                    case '\r': escaped.Append("\\r"); break;
                    case '\t': escaped.Append("\\t"); break;
                    default:
                        if (character < 0x20)
                        {
                            escaped.Append("\\u");
                            escaped.Append(((int)character).ToString("x4", CultureInfo.InvariantCulture));
                        }
                        else
                        {
                            escaped.Append(character);
                        }
                        break;
                }
            }
            escaped.Append('"');
            return escaped.ToString();
        }

        public static string Number(float value)
        {
            return value.ToString("0.###", CultureInfo.InvariantCulture);
        }

        public static string Vector(Vector3 value)
        {
            return "[" + Number(value.x) + "," + Number(value.y) + "," + Number(value.z) + "]";
        }
    }
}
