using System;
using UnityEngine;

namespace Athena.PracticeRange
{
    public sealed class RangeBuilder : MonoBehaviour
    {
        private PracticeRangeApp app;
        private Transform worldRoot;
        private Transform drillRoot;
        private System.Random random;

        public RangePlayer Player { get; private set; }
        public Camera PlayerCamera { get; private set; }
        public Transform DrillRoot { get { return drillRoot; } }

        public void Initialize(PracticeRangeApp owner)
        {
            app = owner;
            random = new System.Random(app.Options.Seed);
            BuildWorld();
        }

        public void ResetDrill()
        {
            random = new System.Random(app.Options.Seed);
            if (drillRoot != null)
            {
                Destroy(drillRoot.gameObject);
            }
            GameObject root = new GameObject("Current Drill");
            root.transform.SetParent(worldRoot, false);
            drillRoot = root.transform;
            Player.ResetForDrill(new Vector3(0f, 1.05f, -12f), Quaternion.identity);
        }

        private void BuildWorld()
        {
            foreach (Camera camera in FindObjectsOfType<Camera>())
            {
                camera.gameObject.SetActive(false);
            }
            foreach (Light light in FindObjectsOfType<Light>())
            {
                light.gameObject.SetActive(false);
            }

            GameObject root = new GameObject("Practice Range World");
            worldRoot = root.transform;
            DontDestroyOnLoad(root);

            CreateBlock("Floor", new Vector3(0f, -0.25f, 8f), new Vector3(42f, 0.5f, 48f), new Color(0.18f, 0.21f, 0.25f), worldRoot);
            CreateBlock("Back Wall", new Vector3(0f, 3f, 31.5f), new Vector3(42f, 6f, 0.5f), new Color(0.31f, 0.34f, 0.38f), worldRoot);
            CreateBlock("Left Wall", new Vector3(-20.75f, 3f, 8f), new Vector3(0.5f, 6f, 48f), new Color(0.31f, 0.34f, 0.38f), worldRoot);
            CreateBlock("Right Wall", new Vector3(20.75f, 3f, 8f), new Vector3(0.5f, 6f, 48f), new Color(0.31f, 0.34f, 0.38f), worldRoot);

            GameObject lightObject = new GameObject("Range Sun");
            lightObject.transform.SetParent(worldRoot, false);
            lightObject.transform.rotation = Quaternion.Euler(48f, -30f, 0f);
            Light sun = lightObject.AddComponent<Light>();
            sun.type = LightType.Directional;
            sun.intensity = 1.1f;
            sun.shadows = LightShadows.Soft;
            RenderSettings.ambientLight = new Color(0.42f, 0.48f, 0.58f);

            GameObject playerObject = new GameObject("Player");
            playerObject.transform.SetParent(worldRoot, false);
            CharacterController controller = playerObject.AddComponent<CharacterController>();
            controller.height = 1.8f;
            controller.radius = 0.35f;
            controller.center = new Vector3(0f, 0.9f, 0f);

            GameObject cameraObject = new GameObject("Player Camera");
            cameraObject.transform.SetParent(playerObject.transform, false);
            cameraObject.transform.localPosition = new Vector3(0f, 1.62f, 0f);
            PlayerCamera = cameraObject.AddComponent<Camera>();
            PlayerCamera.fieldOfView = 70f;
            PlayerCamera.nearClipPlane = 0.05f;
            PlayerCamera.farClipPlane = 100f;
            PlayerCamera.clearFlags = CameraClearFlags.SolidColor;
            PlayerCamera.backgroundColor = new Color(0.47f, 0.60f, 0.74f);
            cameraObject.AddComponent<AudioListener>();

            Player = playerObject.AddComponent<RangePlayer>();
            RangeWeapon weapon = playerObject.AddComponent<RangeWeapon>();
            Player.Initialize(app, controller, PlayerCamera, weapon);
            weapon.Initialize(app, Player, PlayerCamera);
            ResetDrill();
        }

        public GameObject CreateBlock(string name, Vector3 position, Vector3 scale, Color color, Transform parent)
        {
            return CreatePrimitive(name, PrimitiveType.Cube, position, scale, color, parent);
        }

        public GameObject CreatePrimitive(string name, PrimitiveType type, Vector3 position, Vector3 scale, Color color, Transform parent)
        {
            GameObject item = GameObject.CreatePrimitive(type);
            item.name = name;
            item.transform.SetParent(parent, false);
            item.transform.position = position;
            item.transform.localScale = scale;
            Renderer renderer = item.GetComponent<Renderer>();
            if (renderer != null)
            {
                renderer.material = CreateMaterial(color);
            }
            return item;
        }

        public Material CreateMaterial(Color color)
        {
            Shader shader = Shader.Find("Universal Render Pipeline/Lit");
            if (shader == null)
            {
                shader = Shader.Find("Standard");
            }
            Material material = new Material(shader);
            material.color = color;
            return material;
        }

        public Color Variant(Color source, int salt)
        {
            if (!app.Options.Randomize)
            {
                return source;
            }
            System.Random local = new System.Random(unchecked(app.Options.Seed * 397 ^ salt));
            float shift = (float)(local.NextDouble() * 0.12 - 0.06);
            return new Color(
                Mathf.Clamp01(source.r + shift),
                Mathf.Clamp01(source.g + shift),
                Mathf.Clamp01(source.b + shift),
                source.a);
        }

        public Vector3 Jitter(Vector3 position, float radius)
        {
            float x = (float)(random.NextDouble() * 2.0 - 1.0) * radius;
            float z = (float)(random.NextDouble() * 2.0 - 1.0) * radius;
            return position + new Vector3(x, 0f, z);
        }

        public static int StableSalt(string value)
        {
            unchecked
            {
                int hash = 17;
                for (int index = 0; index < value.Length; index++)
                {
                    hash = hash * 31 + value[index];
                }
                return hash;
            }
        }
    }
}
