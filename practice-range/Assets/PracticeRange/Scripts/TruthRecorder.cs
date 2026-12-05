using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;

namespace Athena.PracticeRange
{
    public interface ITruthObject
    {
        string TruthId { get; }
        string TruthKind { get; }
        Renderer TruthRenderer { get; }
        bool TruthActive { get; }
    }

    public sealed class TruthRecorder : MonoBehaviour
    {
        private const float Interval = 1f / 30f;
        private const int MaximumObjects = 256;
        private static readonly HashSet<ITruthObject> Registry = new HashSet<ITruthObject>();
        private readonly List<ITruthObject> snapshot = new List<ITruthObject>();

        private PracticeRangeApp app;
        private float accumulator;
        private long sequence;

        public void Initialize(PracticeRangeApp owner)
        {
            app = owner;
        }

        public static void Register(ITruthObject value)
        {
            if (value != null)
            {
                Registry.Add(value);
            }
        }

        public static void Unregister(ITruthObject value)
        {
            if (value != null)
            {
                Registry.Remove(value);
            }
        }

        private void Update()
        {
            if (app == null || app.Builder == null || app.Builder.Player == null)
            {
                return;
            }
            accumulator += Time.unscaledDeltaTime;
            while (accumulator >= Interval)
            {
                accumulator -= Interval;
                WriteFrame();
            }
        }

        private void WriteFrame()
        {
            sequence++;
            string screenshot = CaptureFrameIfDue();
            RangePlayer player = app.Builder.Player;
            StringBuilder json = new StringBuilder(4096);
            json.Append('{');
            json.Append("\"timestamp\":").Append(Time.realtimeSinceStartup.ToString("0.000", CultureInfo.InvariantCulture));
            json.Append(",\"game_state\":").Append(EvidenceWriter.JsonString(app.Director.StateName()));
            json.Append(",\"player_position\":").Append(EvidenceWriter.Vector(player.transform.position));
            json.Append(",\"facing_deg\":").Append(EvidenceWriter.Number(player.transform.eulerAngles.y));
            json.Append(",\"shields\":").Append(EvidenceWriter.Number(player.Shields));
            json.Append(",\"health\":").Append(EvidenceWriter.Number(player.Health));
            json.Append(",\"ammo\":").Append(player.Weapon.Magazine.ToString(CultureInfo.InvariantCulture));
            json.Append(",\"objects\":[");

            snapshot.Clear();
            foreach (ITruthObject item in Registry)
            {
                if (item != null && item.TruthActive && !string.IsNullOrEmpty(item.TruthId) && item.TruthRenderer != null)
                {
                    snapshot.Add(item);
                }
            }
            snapshot.Sort(delegate(ITruthObject left, ITruthObject right)
            {
                return string.CompareOrdinal(left.TruthId, right.TruthId);
            });

            int written = 0;
            for (int index = 0; index < snapshot.Count && written < MaximumObjects; index++)
            {
                Rect screenBox;
                if (!TryScreenBox(snapshot[index].TruthRenderer.bounds, app.Builder.PlayerCamera, out screenBox))
                {
                    continue;
                }
                if (written > 0)
                {
                    json.Append(',');
                }
                Vector3 center = snapshot[index].TruthRenderer.bounds.center;
                float distance = Vector3.Distance(player.transform.position, center);
                json.Append('{');
                json.Append("\"id\":").Append(EvidenceWriter.JsonString(snapshot[index].TruthId));
                json.Append(",\"kind\":").Append(EvidenceWriter.JsonString(snapshot[index].TruthKind));
                json.Append(",\"distance_m\":").Append(EvidenceWriter.Number(distance));
                json.Append(",\"screen_box\":[")
                    .Append(EvidenceWriter.Number(screenBox.x)).Append(',')
                    .Append(EvidenceWriter.Number(screenBox.y)).Append(',')
                    .Append(EvidenceWriter.Number(screenBox.width)).Append(',')
                    .Append(EvidenceWriter.Number(screenBox.height)).Append(']');
                json.Append('}');
                written++;
            }
            json.Append(']');
            if (screenshot != null)
            {
                json.Append(",\"screenshot\":").Append(EvidenceWriter.JsonString(screenshot));
            }
            json.Append('}');
            app.Evidence.AppendTruth(json.ToString());
        }

        private string CaptureFrameIfDue()
        {
            if (!app.Options.CaptureFrames)
            {
                return null;
            }
            int stride = Mathf.Max(1, 30 / app.Options.FrameRate);
            if (sequence % stride != 0)
            {
                return null;
            }
            string name = "frame-" + sequence.ToString("D8", CultureInfo.InvariantCulture) + ".png";
            ScreenCapture.CaptureScreenshot(Path.Combine(app.Evidence.FramesDirectory, name));
            return name;
        }

        private static bool TryScreenBox(Bounds bounds, Camera camera, out Rect box)
        {
            Vector3 center = bounds.center;
            Vector3 extent = bounds.extents;
            Vector3[] corners =
            {
                center + new Vector3(-extent.x, -extent.y, -extent.z),
                center + new Vector3(-extent.x, -extent.y, extent.z),
                center + new Vector3(-extent.x, extent.y, -extent.z),
                center + new Vector3(-extent.x, extent.y, extent.z),
                center + new Vector3(extent.x, -extent.y, -extent.z),
                center + new Vector3(extent.x, -extent.y, extent.z),
                center + new Vector3(extent.x, extent.y, -extent.z),
                center + new Vector3(extent.x, extent.y, extent.z)
            };
            float minimumX = float.PositiveInfinity;
            float minimumY = float.PositiveInfinity;
            float maximumX = float.NegativeInfinity;
            float maximumY = float.NegativeInfinity;
            bool visible = false;
            for (int index = 0; index < corners.Length; index++)
            {
                Vector3 screen = camera.WorldToScreenPoint(corners[index]);
                if (screen.z <= 0f)
                {
                    continue;
                }
                visible = true;
                minimumX = Mathf.Min(minimumX, screen.x);
                maximumX = Mathf.Max(maximumX, screen.x);
                minimumY = Mathf.Min(minimumY, screen.y);
                maximumY = Mathf.Max(maximumY, screen.y);
            }
            if (!visible)
            {
                box = new Rect();
                return false;
            }
            minimumX = Mathf.Clamp(minimumX, 0f, Screen.width);
            maximumX = Mathf.Clamp(maximumX, 0f, Screen.width);
            minimumY = Mathf.Clamp(minimumY, 0f, Screen.height);
            maximumY = Mathf.Clamp(maximumY, 0f, Screen.height);
            float width = maximumX - minimumX;
            float height = maximumY - minimumY;
            if (width < 1f || height < 1f)
            {
                box = new Rect();
                return false;
            }
            box = new Rect(minimumX, Screen.height - maximumY, width, height);
            return true;
        }
    }
}
