using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using UnityEngine;

namespace Athena.PracticeRange
{
    public enum RangeState
    {
        Loading,
        Cutscene,
        Play,
        Menu,
        Down,
        MissionEnd
    }

    public sealed class DrillDirector : MonoBehaviour
    {
        public static readonly string[] DrillNames =
        {
            "look",
            "move",
            "static_targets",
            "moving_targets",
            "friend_or_foe",
            "pickups",
            "use_switch",
            "survive",
            "heavy",
            "mission"
        };

        private PracticeRangeApp app;
        private readonly List<TargetActor> lookMarkers = new List<TargetActor>();
        private Coroutine transition;
        private string currentDrill;
        private float drillElapsed;
        private float lookHeld;
        private int lookIndex;
        private int livingEnemies;
        private int shots;
        private int hits;
        private int friendlyHits;
        private int timesDown;
        private bool waypointComplete;
        private bool switchUsed;
        private bool doorCrossed;
        private bool riflePicked;
        private bool reloaded;
        private bool swapped;
        private bool finishing;
        private Transform focusTransform;

        public RangeState State { get; private set; }
        public bool HasActiveDrill { get { return !string.IsNullOrEmpty(currentDrill); } }
        public bool InputAllowed { get { return HasActiveDrill && State == RangeState.Play && !finishing; } }
        public bool EnemiesShootBack { get { return currentDrill == "survive" || currentDrill == "mission"; } }
        public float DrillElapsed { get { return drillElapsed; } }
        public string CurrentDrill { get { return currentDrill ?? "none"; } }
        public Transform FocusTransform { get { return focusTransform; } }

        public string Objective
        {
            get
            {
                switch (currentDrill)
                {
                    case "look": return "Hold the reticle on each white marker (" + Mathf.Min(lookIndex + 1, lookMarkers.Count) + "/" + lookMarkers.Count + ")";
                    case "move": return "Follow the cyan waypoint gates";
                    case "static_targets": return "Shoot every stationary red target";
                    case "moving_targets": return "Track and hit every moving red target";
                    case "friend_or_foe": return "Shoot red enemies only; green cylinders are allies";
                    case "pickups": return "Collect the rifle, reload, collect the launcher, then swap";
                    case "use_switch": return "Use the yellow switch and go through the door";
                    case "survive": return "Use cover and defeat enemies that shoot back";
                    case "heavy": return "Get behind the heavy and hit its orange weak point";
                    case "mission": return "Clear the course: waypoints, switch, and enemies";
                    default: return "F1-F10 select a deterministic drill";
                }
            }
        }

        public string Prompt
        {
            get
            {
                if (currentDrill == "pickups")
                {
                    return "Use: pick up equipment    Reload / Swap as prompted";
                }
                if (currentDrill == "use_switch" || currentDrill == "mission")
                {
                    return "Use: activate switch";
                }
                return "R: reload    Q: swap    Space: jump    P/Esc: pause";
            }
        }

        public static bool IsKnownDrill(string drill)
        {
            return Array.IndexOf(DrillNames, drill) >= 0;
        }

        public void Initialize(PracticeRangeApp owner)
        {
            app = owner;
            State = RangeState.Loading;
        }

        private void Update()
        {
            if (!InputAllowed)
            {
                return;
            }
            drillElapsed += Time.deltaTime;
            if (currentDrill == "look")
            {
                UpdateLookDrill();
            }
            if (drillElapsed >= (currentDrill == "mission" ? 180f : 120f))
            {
                Finish(false);
            }
        }

        public void StartDrill(string drill)
        {
            if (!IsKnownDrill(drill))
            {
                throw new ArgumentException("unknown drill", "drill");
            }
            if (transition != null)
            {
                StopCoroutine(transition);
            }
            currentDrill = drill;
            ResetProgress();
            app.Builder.ResetDrill();
            app.Hud.SetResult(null);
            transition = StartCoroutine(BeginDrill());
        }

        public void RestartDrill()
        {
            if (HasActiveDrill)
            {
                StartDrill(currentDrill);
            }
        }

        public void TogglePause()
        {
            if (State == RangeState.Play)
            {
                State = RangeState.Menu;
                Cursor.lockState = CursorLockMode.None;
                Cursor.visible = true;
            }
            else if (State == RangeState.Menu)
            {
                State = RangeState.Play;
                Cursor.lockState = CursorLockMode.Locked;
                Cursor.visible = false;
            }
        }

        private IEnumerator BeginDrill()
        {
            State = RangeState.Loading;
            yield return new WaitForSecondsRealtime(0.75f);
            BuildDrill(currentDrill);
            if (currentDrill == "mission")
            {
                State = RangeState.Cutscene;
                float elapsed = 0f;
                while (elapsed < 3f)
                {
                    elapsed += Time.unscaledDeltaTime;
                    app.Builder.PlayerCamera.transform.localRotation = Quaternion.Euler(
                        2f,
                        Mathf.Lerp(-18f, 18f, elapsed / 3f),
                        0f);
                    yield return null;
                }
                app.Builder.PlayerCamera.transform.localRotation = Quaternion.identity;
            }
            State = RangeState.Play;
            transition = null;
        }

        private void ResetProgress()
        {
            finishing = false;
            drillElapsed = 0f;
            lookHeld = 0f;
            lookIndex = 0;
            livingEnemies = 0;
            shots = 0;
            hits = 0;
            friendlyHits = 0;
            timesDown = 0;
            waypointComplete = false;
            switchUsed = false;
            doorCrossed = false;
            riflePicked = false;
            reloaded = false;
            swapped = false;
            focusTransform = null;
            lookMarkers.Clear();
        }

        private void BuildDrill(string drill)
        {
            switch (drill)
            {
                case "look": BuildLook(); break;
                case "move": BuildMove(false); break;
                case "static_targets": BuildTargets(false); break;
                case "moving_targets": BuildTargets(true); break;
                case "friend_or_foe": BuildFriendOrFoe(); break;
                case "pickups": BuildPickups(); break;
                case "use_switch": BuildSwitch(); break;
                case "survive": BuildSurvive(); break;
                case "heavy": BuildHeavy(); break;
                case "mission": BuildMission(); break;
            }
        }

        private void BuildLook()
        {
            Vector3[] positions =
            {
                new Vector3(-8f, 2.5f, 6f),
                new Vector3(0f, 4.5f, 11f),
                new Vector3(8f, 1.5f, 8f),
                new Vector3(-4f, 1.2f, 17f),
                new Vector3(5f, 3.2f, 21f)
            };
            for (int index = 0; index < positions.Length; index++)
            {
                TargetActor marker = SpawnTarget("marker-" + (index + 1), "look_marker", positions[index], "still", index, false);
                lookMarkers.Add(marker);
            }
            focusTransform = lookMarkers[0].transform;
        }

        private void BuildMove(bool mission)
        {
            Transform root = app.Builder.DrillRoot;
            app.Builder.CreateBlock("Low Wall", new Vector3(-2f, 0.6f, 3f), new Vector3(7f, 1.2f, 0.7f), new Color(0.45f, 0.48f, 0.52f), root);
            app.Builder.CreateBlock("Obstacle", new Vector3(5f, 1.5f, 8f), new Vector3(4f, 3f, 2f), new Color(0.42f, 0.45f, 0.49f), root);
            GameObject ramp = app.Builder.CreateBlock("Ramp", new Vector3(-5f, 0.8f, 12f), new Vector3(5f, 0.4f, 7f), new Color(0.46f, 0.49f, 0.53f), root);
            ramp.transform.rotation = Quaternion.Euler(15f, 0f, 0f);
            app.Builder.CreateBlock("Platform", new Vector3(-5f, 2f, 20f), new Vector3(8f, 0.5f, 7f), new Color(0.46f, 0.49f, 0.53f), root);

            Vector3[] gates = mission
                ? new[] { new Vector3(-7f, 1.5f, 1f), new Vector3(7f, 1.5f, 7f), new Vector3(-5f, 3.4f, 17f) }
                : new[] { new Vector3(-8f, 1.5f, 0f), new Vector3(7f, 1.5f, 6f), new Vector3(-7f, 1.5f, 10f), new Vector3(-5f, 3.4f, 17f), new Vector3(4f, 3.4f, 22f) };
            WaypointCourse course = new GameObject("Waypoint Course").AddComponent<WaypointCourse>();
            course.transform.SetParent(root, false);
            course.ConfigureOwner(app);
            for (int index = 0; index < gates.Length; index++)
            {
                CreateWaypointGate(course, index, gates.Length, gates[index]);
            }
        }

        private void CreateWaypointGate(WaypointCourse owner, int index, int count, Vector3 position)
        {
            GameObject gate = new GameObject("Waypoint " + (index + 1));
            gate.transform.SetParent(app.Builder.DrillRoot, false);
            gate.transform.position = position;
            BoxCollider trigger = gate.AddComponent<BoxCollider>();
            trigger.size = new Vector3(3.4f, 3f, 1f);
            trigger.isTrigger = true;
            Color cyan = app.Builder.Variant(new Color(0.05f, 0.85f, 0.95f), 700 + index);
            app.Builder.CreateBlock("Left Post", position + new Vector3(-1.5f, 0f, 0f), new Vector3(0.18f, 3f, 0.18f), cyan, gate.transform);
            app.Builder.CreateBlock("Right Post", position + new Vector3(1.5f, 0f, 0f), new Vector3(0.18f, 3f, 0.18f), cyan, gate.transform);
            GameObject bar = app.Builder.CreateBlock("Gate Bar", position + new Vector3(0f, 1.45f, 0f), new Vector3(3.2f, 0.18f, 0.18f), cyan, gate.transform);
            WaypointCourse waypoint = gate.AddComponent<WaypointCourse>();
            waypoint.ConfigureGate(app, owner, index, count, "waypoint-" + (index + 1), bar.GetComponent<Renderer>());
            if (index == 0)
            {
                focusTransform = gate.transform;
            }
        }

        private void BuildTargets(bool moving)
        {
            Vector3[] positions =
            {
                new Vector3(-8f, 1f, 6f),
                new Vector3(0f, 1f, 12f),
                new Vector3(8f, 1f, 17f),
                new Vector3(-4f, 1f, 23f)
            };
            string[] motions = { "strafe", "patrol", "orbit", "approach" };
            for (int index = 0; index < positions.Length; index++)
            {
                SpawnTarget(
                    (moving ? "moving-" : "static-") + (index + 1),
                    index == 2 && moving ? "fast" : "light",
                    positions[index],
                    moving ? motions[index] : "still",
                    index,
                    true);
            }
        }

        private void BuildFriendOrFoe()
        {
            SpawnTarget("enemy-1", "light", new Vector3(-7f, 1f, 7f), "still", 1, true);
            SpawnTarget("ally-1", "ally", new Vector3(-2f, 1f, 10f), "still", 2, false);
            SpawnTarget("enemy-2", "fast", new Vector3(3f, 1f, 13f), "strafe", 3, true);
            SpawnTarget("ally-2", "ally", new Vector3(8f, 1f, 17f), "still", 4, false);
            SpawnTarget("enemy-3", "light", new Vector3(-5f, 1f, 22f), "patrol", 5, true);
        }

        private void BuildPickups()
        {
            app.Builder.Player.Weapon.SetAmmo(2, 0);
            SpawnPickup("pickup-rifle", "rifle", PrimitiveType.Cube, new Vector3(-5f, 0.35f, 5f), new Vector3(2.4f, 0.25f, 0.45f));
            SpawnPickup("pickup-ammo", "ammo", PrimitiveType.Cube, new Vector3(0f, 0.35f, 9f), new Vector3(0.65f, 0.65f, 0.65f));
            SpawnPickup("pickup-launcher", "launcher", PrimitiveType.Cylinder, new Vector3(5f, 0.4f, 13f), new Vector3(0.5f, 1.6f, 0.5f));
        }

        private void SpawnPickup(string identifier, string kind, PrimitiveType type, Vector3 position, Vector3 scale)
        {
            GameObject item = app.Builder.CreatePrimitive(
                identifier,
                type,
                position,
                scale,
                app.Builder.Variant(new Color(0.1f, 0.42f, 0.95f), RangeBuilder.StableSalt(identifier)),
                app.Builder.DrillRoot);
            item.AddComponent<PickupActor>().Configure(app, identifier, kind);
            if (focusTransform == null)
            {
                focusTransform = item.transform;
            }
        }

        private void BuildSwitch()
        {
            BuildSwitchAt(new Vector3(0f, 1f, 8f), new Vector3(0f, 2f, 15f));
        }

        private void BuildSwitchAt(Vector3 switchPosition, Vector3 doorPosition)
        {
            app.Builder.CreateBlock("Switch Post", switchPosition - Vector3.up * 0.6f, new Vector3(0.35f, 1.5f, 0.35f), Color.gray, app.Builder.DrillRoot);
            GameObject door = app.Builder.CreateBlock("Door", doorPosition, new Vector3(7f, 4f, 0.7f), new Color(0.35f, 0.38f, 0.42f), app.Builder.DrillRoot);
            GameObject switchObject = app.Builder.CreateBlock(
                "switch-1",
                switchPosition,
                new Vector3(0.8f, 0.8f, 0.4f),
                app.Builder.Variant(new Color(1f, 0.82f, 0.05f), 900),
                app.Builder.DrillRoot);
            SwitchDoor rangeSwitch = switchObject.AddComponent<SwitchDoor>();
            rangeSwitch.Configure(app, "switch-1", door.transform);

            GameObject exit = new GameObject("Door Exit");
            exit.transform.SetParent(app.Builder.DrillRoot, false);
            exit.transform.position = doorPosition + Vector3.forward * 2f;
            BoxCollider trigger = exit.AddComponent<BoxCollider>();
            trigger.size = new Vector3(6f, 3f, 1f);
            trigger.isTrigger = true;
            exit.AddComponent<SwitchDoor>().ConfigureExit(app, rangeSwitch);
            focusTransform = switchObject.transform;
        }

        private void BuildSurvive()
        {
            app.Builder.CreateBlock("Cover Left", new Vector3(-5f, 1.4f, 4f), new Vector3(3f, 2.8f, 1.2f), new Color(0.43f, 0.46f, 0.5f), app.Builder.DrillRoot);
            app.Builder.CreateBlock("Cover Right", new Vector3(5f, 1.4f, 8f), new Vector3(3f, 2.8f, 1.2f), new Color(0.43f, 0.46f, 0.5f), app.Builder.DrillRoot);
            SpawnTarget("survive-light-1", "light", new Vector3(-8f, 1f, 15f), "strafe", 1, true);
            SpawnTarget("survive-fast-1", "fast", new Vector3(0f, 1f, 20f), "approach", 2, true);
            SpawnTarget("survive-light-2", "light", new Vector3(8f, 1f, 17f), "patrol", 3, true);
        }

        private void BuildHeavy()
        {
            SpawnTarget("heavy-1", "heavy", new Vector3(0f, 1.5f, 11f), "still", 1, true);
            app.Builder.CreateBlock("Heavy Cover", new Vector3(0f, 1.2f, 18f), new Vector3(4f, 2.4f, 1f), new Color(0.42f, 0.45f, 0.49f), app.Builder.DrillRoot);
        }

        private void BuildMission()
        {
            BuildMove(true);
            BuildSwitchAt(new Vector3(7f, 1f, 20f), new Vector3(0f, 2f, 27f));
            SpawnTarget("mission-light", "light", new Vector3(-8f, 1f, 9f), "strafe", 1, true);
            SpawnTarget("mission-fast", "fast", new Vector3(7f, 1f, 14f), "orbit", 2, true);
            SpawnTarget("mission-heavy", "heavy", new Vector3(0f, 1.5f, 23f), "still", 3, true);
        }

        private TargetActor SpawnTarget(string identifier, string kind, Vector3 position, string motion, int phase, bool countsAsEnemy)
        {
            PrimitiveType type = PrimitiveType.Cube;
            Vector3 scale = new Vector3(1.2f, 1.8f, 1.1f);
            Color color = new Color(0.92f, 0.08f, 0.06f);
            if (kind == "light")
            {
                type = PrimitiveType.Cube;
            }
            else if (kind == "fast" || kind == "look_marker")
            {
                type = PrimitiveType.Sphere;
                scale = kind == "fast" ? Vector3.one * 1.1f : Vector3.one * 0.75f;
                color = kind == "fast" ? new Color(0.95f, 0.12f, 0.08f) : Color.white;
            }
            else if (kind == "heavy")
            {
                type = PrimitiveType.Capsule;
                scale = new Vector3(1.35f, 1.45f, 1.35f);
                color = new Color(0.42f, 0.03f, 0.12f);
            }
            else if (kind == "ally")
            {
                type = PrimitiveType.Cylinder;
                scale = new Vector3(0.8f, 1.3f, 0.8f);
                color = new Color(0.12f, 0.82f, 0.28f);
            }
            GameObject item = app.Builder.CreatePrimitive(
                identifier,
                type,
                app.Builder.Jitter(position, 0.15f),
                scale,
                app.Builder.Variant(color, RangeBuilder.StableSalt(identifier)),
                app.Builder.DrillRoot);
            if (kind == "heavy")
            {
                item.transform.rotation = Quaternion.Euler(0f, 180f, 0f);
            }
            TargetActor actor = item.AddComponent<TargetActor>();
            actor.Configure(app, identifier, kind, motion, phase * 0.7f);
            if (countsAsEnemy)
            {
                livingEnemies++;
            }
            if (focusTransform == null)
            {
                focusTransform = actor.transform;
            }
            return actor;
        }

        private void UpdateLookDrill()
        {
            if (lookIndex >= lookMarkers.Count)
            {
                Finish(true);
                return;
            }
            TargetActor target = lookMarkers[lookIndex];
            focusTransform = target.transform;
            if (app.Builder.Player.LookingAt(target, 2.2f))
            {
                lookHeld += Time.deltaTime;
                if (lookHeld >= 0.65f)
                {
                    target.gameObject.SetActive(false);
                    lookIndex++;
                    lookHeld = 0f;
                    if (lookIndex >= lookMarkers.Count)
                    {
                        Finish(true);
                    }
                }
            }
            else
            {
                lookHeld = 0f;
            }
        }

        public void TargetDefeated(TargetActor target)
        {
            if (target.IsAlly)
            {
                return;
            }
            livingEnemies = Mathf.Max(0, livingEnemies - 1);
            if (livingEnemies == 0)
            {
                if (currentDrill == "static_targets" || currentDrill == "moving_targets"
                    || currentDrill == "survive" || currentDrill == "heavy")
                {
                    Finish(true);
                }
                else if (currentDrill == "friend_or_foe")
                {
                    Finish(friendlyHits == 0);
                }
                else
                {
                    CheckMissionComplete();
                }
            }
        }

        public void RecordShot()
        {
            shots++;
        }

        public void RecordHit(bool friendly)
        {
            hits++;
            if (friendly)
            {
                friendlyHits++;
            }
        }

        public void NotifyWeaponAction(string action)
        {
            if (action == "pickup_rifle")
            {
                riflePicked = true;
            }
            else if (action == "reload" && riflePicked)
            {
                reloaded = true;
            }
            else if (action == "swap" && riflePicked && reloaded)
            {
                swapped = true;
            }
            if (currentDrill == "pickups" && riflePicked && reloaded && swapped)
            {
                Finish(true);
            }
        }

        public void NotifySwitchUsed()
        {
            switchUsed = true;
        }

        public void NotifyDoorCrossed()
        {
            doorCrossed = true;
            if (currentDrill == "use_switch")
            {
                Finish(switchUsed);
            }
            else
            {
                CheckMissionComplete();
            }
        }

        public void NotifyWaypoint(int completed, int total, Transform nextWaypoint)
        {
            waypointComplete = completed >= total;
            if (nextWaypoint != null)
            {
                focusTransform = nextWaypoint;
            }
            if (currentDrill == "move" && waypointComplete)
            {
                Finish(true);
            }
            else
            {
                CheckMissionComplete();
            }
        }

        public void PlayerDown()
        {
            if (!InputAllowed)
            {
                return;
            }
            timesDown++;
            StartCoroutine(RecoverPlayer());
        }

        private IEnumerator RecoverPlayer()
        {
            State = RangeState.Down;
            yield return new WaitForSecondsRealtime(1.5f);
            app.Builder.Player.Restore();
            State = RangeState.Play;
        }

        private void CheckMissionComplete()
        {
            if (currentDrill == "mission" && livingEnemies == 0 && waypointComplete && switchUsed && doorCrossed)
            {
                Finish(true);
            }
        }

        private void Finish(bool completed)
        {
            if (finishing || !HasActiveDrill)
            {
                return;
            }
            finishing = true;
            State = RangeState.MissionEnd;
            DrillResult result = new DrillResult(
                currentDrill,
                app.Options.Seed,
                completed,
                drillElapsed,
                shots,
                hits,
                friendlyHits,
                timesDown);
            app.Evidence.AppendResult(result);
            app.Hud.SetResult(result);
            Cursor.lockState = CursorLockMode.None;
            Cursor.visible = true;
        }

        public string StateName()
        {
            switch (State)
            {
                case RangeState.Play: return "play";
                case RangeState.Cutscene: return "cutscene";
                case RangeState.Loading: return "loading";
                case RangeState.Menu: return "menu";
                case RangeState.Down: return "down";
                default: return "mission_end";
            }
        }
    }

    public sealed class DrillResult
    {
        public readonly string Drill;
        public readonly int Seed;
        public readonly bool Completed;
        public readonly float TimeSeconds;
        public readonly int Shots;
        public readonly int Hits;
        public readonly int FriendlyHits;
        public readonly int TimesDown;

        public DrillResult(string drill, int seed, bool completed, float timeSeconds, int shots, int hits, int friendlyHits, int timesDown)
        {
            Drill = drill;
            Seed = seed;
            Completed = completed;
            TimeSeconds = timeSeconds;
            Shots = shots;
            Hits = hits;
            FriendlyHits = friendlyHits;
            TimesDown = timesDown;
        }

        public float Accuracy { get { return Shots == 0 ? 0f : (float)Hits / Shots; } }

        public string ToJson()
        {
            return "{"
                + "\"drill\":" + EvidenceWriter.JsonString(Drill) + ","
                + "\"seed\":" + Seed.ToString(CultureInfo.InvariantCulture) + ","
                + "\"completed\":" + (Completed ? "true" : "false") + ","
                + "\"time\":" + EvidenceWriter.Number(TimeSeconds) + ","
                + "\"shots\":" + Shots.ToString(CultureInfo.InvariantCulture) + ","
                + "\"hits\":" + Hits.ToString(CultureInfo.InvariantCulture) + ","
                + "\"accuracy\":" + EvidenceWriter.Number(Accuracy) + ","
                + "\"friendly_hits\":" + FriendlyHits.ToString(CultureInfo.InvariantCulture) + ","
                + "\"times_down\":" + TimesDown.ToString(CultureInfo.InvariantCulture)
                + "}";
        }
    }
}
