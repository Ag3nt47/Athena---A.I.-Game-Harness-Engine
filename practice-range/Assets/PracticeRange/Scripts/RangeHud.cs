using System.Text;
using UnityEngine;
using UnityEngine.UI;

namespace Athena.PracticeRange
{
    public sealed class RangeHud : MonoBehaviour
    {
        private PracticeRangeApp app;
        private Canvas canvas;
        private Text objective;
        private Text weapon;
        private Text prompt;
        private Text reticle;
        private Text tracker;
        private Text marker;
        private Text state;
        private Text result;
        private Image shieldFill;
        private Image healthFill;
        private Image topLetterbox;
        private Image bottomLetterbox;
        private DrillResult currentResult;
        private Font hudFont;

        public void Initialize(PracticeRangeApp owner)
        {
            app = owner;
            Build();
            app.Evidence.WriteHudLayout(LayoutJson());
        }

        public void ShowSelection()
        {
            if (state != null)
            {
                state.text = "ATHENA PRACTICE RANGE\nF1-F10 select a drill";
            }
        }

        public void SetResult(DrillResult value)
        {
            currentResult = value;
            if (result == null)
            {
                return;
            }
            if (value == null)
            {
                result.gameObject.SetActive(false);
                return;
            }
            result.gameObject.SetActive(true);
            result.text = (value.Completed ? "DRILL COMPLETE" : "DRILL ENDED")
                + "\n" + value.Drill
                + "\nTime " + value.TimeSeconds.ToString("0.0") + " s"
                + "   Accuracy " + (value.Accuracy * 100f).ToString("0.0") + "%"
                + "\nFriendly hits " + value.FriendlyHits + "   Downs " + value.TimesDown
                + "\nPress F1-F10 to continue";
        }

        private void Update()
        {
            if (app == null || app.Builder == null || app.Builder.Player == null)
            {
                return;
            }
            RangePlayer player = app.Builder.Player;
            shieldFill.fillAmount = player.Shields / 100f;
            healthFill.fillAmount = player.Health / 100f;
            weapon.text = player.Weapon.WeaponName.ToUpperInvariant()
                + "\n" + player.Weapon.Magazine + " / " + player.Weapon.Reserve;
            objective.text = app.Director.Objective;
            prompt.text = DevicePrompt(app.Director.Prompt, player.DeviceFamily);
            tracker.text = "TRACKER\n" + app.Director.CurrentDrill.ToUpperInvariant()
                + "\nseed " + app.Options.Seed;

            Transform focus = app.Director.FocusTransform;
            if (focus != null && app.Director.HasActiveDrill)
            {
                float distance = Vector3.Distance(player.transform.position, focus.position);
                marker.text = "◇ " + distance.ToString("0") + " m";
                marker.gameObject.SetActive(true);
            }
            else
            {
                marker.gameObject.SetActive(false);
            }

            UpdateReticle();
            bool cutscene = app.Director.HasActiveDrill && app.Director.State == RangeState.Cutscene;
            topLetterbox.gameObject.SetActive(cutscene);
            bottomLetterbox.gameObject.SetActive(cutscene);

            if (!app.Director.HasActiveDrill)
            {
                state.gameObject.SetActive(true);
                state.text = "ATHENA PRACTICE RANGE\nF1-F10 select a drill";
            }
            else if (app.Director.State == RangeState.Play)
            {
                state.gameObject.SetActive(false);
            }
            else
            {
                state.gameObject.SetActive(true);
                state.text = StateMessage(app.Director.State);
            }
            if (currentResult != null)
            {
                result.gameObject.SetActive(true);
            }
        }

        private void UpdateReticle()
        {
            reticle.color = Color.white;
            RaycastHit hit;
            Camera camera = app.Builder.PlayerCamera;
            if (Physics.Raycast(camera.transform.position, camera.transform.forward, out hit, 120f))
            {
                TargetActor target = hit.collider.GetComponentInParent<TargetActor>();
                if (target != null)
                {
                    reticle.color = target.IsAlly ? new Color(0.15f, 1f, 0.35f) : new Color(1f, 0.18f, 0.12f);
                }
            }
        }

        private void Build()
        {
            hudFont = Font.CreateDynamicFontFromOSFont(
                new[] { "Segoe UI", "Arial", "Helvetica", "Liberation Sans" },
                18);
            if (hudFont == null)
            {
                hudFont = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
            }
            GameObject canvasObject = new GameObject("Practice Range HUD");
            canvasObject.transform.SetParent(transform, false);
            canvas = canvasObject.AddComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            CanvasScaler scaler = canvasObject.AddComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(1280f, 720f);
            scaler.matchWidthOrHeight = 0.5f;
            canvasObject.AddComponent<GraphicRaycaster>();

            objective = CreateText("Objective", new Vector2(0.02f, 0.88f), new Vector2(0.36f, 0.97f), 19, TextAnchor.MiddleLeft);
            weapon = CreateText("Ammo", new Vector2(0.82f, 0.87f), new Vector2(0.98f, 0.97f), 22, TextAnchor.MiddleLeft);
            prompt = CreateText("Prompt", new Vector2(0.30f, 0.04f), new Vector2(0.70f, 0.10f), 18, TextAnchor.MiddleCenter);
            reticle = CreateText("Reticle", new Vector2(0.47f, 0.45f), new Vector2(0.53f, 0.55f), 30, TextAnchor.MiddleCenter);
            reticle.text = "+";
            tracker = CreateText("Tracker", new Vector2(0.02f, 0.04f), new Vector2(0.18f, 0.19f), 15, TextAnchor.MiddleCenter);
            marker = CreateText("Marker", new Vector2(0.45f, 0.60f), new Vector2(0.55f, 0.67f), 17, TextAnchor.MiddleCenter);
            marker.color = new Color(0.08f, 0.93f, 1f);
            state = CreateText("State", new Vector2(0.25f, 0.38f), new Vector2(0.75f, 0.62f), 30, TextAnchor.MiddleCenter);
            result = CreateText("Results", new Vector2(0.23f, 0.28f), new Vector2(0.77f, 0.72f), 25, TextAnchor.MiddleCenter);
            result.gameObject.SetActive(false);

            shieldFill = CreateBar("Shields", new Vector2(0.36f, 0.94f), new Vector2(0.64f, 0.97f), new Color(0.12f, 0.82f, 0.98f));
            healthFill = CreateBar("Health", new Vector2(0.42f, 0.91f), new Vector2(0.58f, 0.93f), new Color(0.92f, 0.92f, 0.94f));
            topLetterbox = CreateImage("Top Letterbox", new Vector2(0f, 0.86f), new Vector2(1f, 1f), Color.black);
            bottomLetterbox = CreateImage("Bottom Letterbox", new Vector2(0f, 0f), new Vector2(1f, 0.14f), Color.black);
            topLetterbox.gameObject.SetActive(false);
            bottomLetterbox.gameObject.SetActive(false);
        }

        private Text CreateText(string name, Vector2 minimum, Vector2 maximum, int size, TextAnchor alignment)
        {
            Image panel = CreateImage(name + " Panel", minimum, maximum, new Color(0.03f, 0.06f, 0.10f, 0.78f));
            GameObject textObject = new GameObject(name);
            textObject.transform.SetParent(panel.transform, false);
            RectTransform rectangle = textObject.AddComponent<RectTransform>();
            rectangle.anchorMin = Vector2.zero;
            rectangle.anchorMax = Vector2.one;
            rectangle.offsetMin = new Vector2(10f, 5f);
            rectangle.offsetMax = new Vector2(-10f, -5f);
            Text text = textObject.AddComponent<Text>();
            text.font = hudFont;
            text.fontSize = size;
            text.alignment = alignment;
            text.color = new Color(0.90f, 0.95f, 1f);
            text.horizontalOverflow = HorizontalWrapMode.Wrap;
            text.verticalOverflow = VerticalWrapMode.Overflow;
            return text;
        }

        private Image CreateBar(string name, Vector2 minimum, Vector2 maximum, Color color)
        {
            Image background = CreateImage(name + " Background", minimum, maximum, new Color(0.05f, 0.08f, 0.12f, 0.9f));
            GameObject fillObject = new GameObject(name + " Fill");
            fillObject.transform.SetParent(background.transform, false);
            RectTransform rectangle = fillObject.AddComponent<RectTransform>();
            rectangle.anchorMin = new Vector2(0.01f, 0.15f);
            rectangle.anchorMax = new Vector2(0.99f, 0.85f);
            rectangle.offsetMin = Vector2.zero;
            rectangle.offsetMax = Vector2.zero;
            Image fill = fillObject.AddComponent<Image>();
            fill.color = color;
            fill.type = Image.Type.Filled;
            fill.fillMethod = Image.FillMethod.Horizontal;
            fill.fillOrigin = 0;
            return fill;
        }

        private Image CreateImage(string name, Vector2 minimum, Vector2 maximum, Color color)
        {
            GameObject item = new GameObject(name);
            item.transform.SetParent(canvas.transform, false);
            RectTransform rectangle = item.AddComponent<RectTransform>();
            rectangle.anchorMin = minimum;
            rectangle.anchorMax = maximum;
            rectangle.offsetMin = Vector2.zero;
            rectangle.offsetMax = Vector2.zero;
            Image image = item.AddComponent<Image>();
            image.color = color;
            return image;
        }

        private static string DevicePrompt(string source, string device)
        {
            if (device == "gamepad")
            {
                return source.Replace("Use:", "X:").Replace("R:", "Y:").Replace("Q:", "A:").Replace("Space:", "RB:");
            }
            return source.Replace("Use:", "E:");
        }

        private static string StateMessage(RangeState value)
        {
            switch (value)
            {
                case RangeState.Loading: return "LOADING";
                case RangeState.Cutscene: return "RANGE CONTROL\nAll systems ready. Complete the course.";
                case RangeState.Menu: return "PAUSED\nPress P or Escape to resume";
                case RangeState.Down: return "DOWN\nReinitializing";
                default: return "RESULTS";
            }
        }

        private static string LayoutJson()
        {
            StringBuilder json = new StringBuilder();
            json.Append("{\"format_version\":1,\"coordinate_space\":\"normalized_top_left\",\"regions\":{");
            json.Append("\"objective\":[0.02,0.03,0.34,0.09],");
            json.Append("\"shields\":[0.36,0.03,0.28,0.03],");
            json.Append("\"health\":[0.42,0.07,0.16,0.02],");
            json.Append("\"ammo\":[0.82,0.03,0.16,0.10],");
            json.Append("\"reticle\":[0.47,0.45,0.06,0.10],");
            json.Append("\"tracker\":[0.02,0.81,0.16,0.15],");
            json.Append("\"prompt\":[0.30,0.90,0.40,0.06],");
            json.Append("\"objective_marker\":[0.45,0.33,0.10,0.07]");
            json.Append("}}");
            return json.ToString();
        }
    }
}
