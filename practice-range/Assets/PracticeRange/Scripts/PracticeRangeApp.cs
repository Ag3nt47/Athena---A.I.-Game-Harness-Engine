using System;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.Controls;

namespace Athena.PracticeRange
{
    public sealed class PracticeRangeApp : MonoBehaviour
    {
        public CommandLineOptions Options { get; private set; }
        public RangeBuilder Builder { get; private set; }
        public DrillDirector Director { get; private set; }
        public RangeHud Hud { get; private set; }
        public EvidenceWriter Evidence { get; private set; }
        public TruthRecorder Truth { get; private set; }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void Install()
        {
            if (FindObjectOfType<PracticeRangeApp>() != null)
            {
                return;
            }
            GameObject root = new GameObject("Athena Practice Range");
            DontDestroyOnLoad(root);
            root.AddComponent<PracticeRangeApp>();
        }

        private void Awake()
        {
            Application.targetFrameRate = 60;
            Time.fixedDeltaTime = 1f / 60f;
            try
            {
                Options = CommandLineOptions.Parse(Environment.GetCommandLineArgs());
            }
            catch (Exception error)
            {
                Debug.LogError("Practice range options are invalid: " + error.Message);
                Options = CommandLineOptions.Parse(new string[0]);
            }

            Evidence = gameObject.AddComponent<EvidenceWriter>();
            Builder = gameObject.AddComponent<RangeBuilder>();
            Director = gameObject.AddComponent<DrillDirector>();
            Hud = gameObject.AddComponent<RangeHud>();
            Truth = gameObject.AddComponent<TruthRecorder>();

            Evidence.Initialize(Options);
            Builder.Initialize(this);
            Director.Initialize(this);
            Hud.Initialize(this);
            Truth.Initialize(this);
        }

        private void Start()
        {
            Hud.ShowSelection();
            if (Options.AutoStart)
            {
                Director.StartDrill(Options.DrillName);
            }
        }

        private void Update()
        {
            Keyboard keyboard = Keyboard.current;
            if (keyboard == null)
            {
                return;
            }

            for (int index = 0; index < DrillDirector.DrillNames.Length; index++)
            {
                KeyControl key = FunctionKey(keyboard, index);
                if (key != null && key.wasPressedThisFrame)
                {
                    Director.StartDrill(DrillDirector.DrillNames[index]);
                    return;
                }
            }

            if (keyboard.escapeKey.wasPressedThisFrame || keyboard.pKey.wasPressedThisFrame)
            {
                Director.TogglePause();
            }
            if (keyboard.backspaceKey.wasPressedThisFrame && Director.HasActiveDrill)
            {
                Director.RestartDrill();
            }
        }

        private static KeyControl FunctionKey(Keyboard keyboard, int index)
        {
            switch (index)
            {
                case 0: return keyboard.f1Key;
                case 1: return keyboard.f2Key;
                case 2: return keyboard.f3Key;
                case 3: return keyboard.f4Key;
                case 4: return keyboard.f5Key;
                case 5: return keyboard.f6Key;
                case 6: return keyboard.f7Key;
                case 7: return keyboard.f8Key;
                case 8: return keyboard.f9Key;
                case 9: return keyboard.f10Key;
                default: return null;
            }
        }

        private void OnApplicationQuit()
        {
            if (Evidence != null)
            {
                Evidence.Close();
            }
        }
    }
}
