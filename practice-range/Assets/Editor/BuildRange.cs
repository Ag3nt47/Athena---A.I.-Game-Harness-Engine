using System;
using System.IO;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEngine;

namespace Athena.PracticeRange.Editor
{
    public static class BuildRange
    {
        private const string ScenePath = "Assets/PracticeRange/Scenes/Bootstrap.unity";

        [MenuItem("Athena/Build Windows Practice Range")]
        public static void Build()
        {
            string output = ReadRequiredOption("-buildOutput");
            output = Path.GetFullPath(output);
            if (!string.Equals(Path.GetExtension(output), ".exe", StringComparison.OrdinalIgnoreCase))
            {
                throw new ArgumentException("-buildOutput must name a Windows .exe file.");
            }

            string parent = Path.GetDirectoryName(output);
            if (string.IsNullOrWhiteSpace(parent))
            {
                throw new ArgumentException("-buildOutput must include a parent directory.");
            }
            Directory.CreateDirectory(parent);

            if (AssetDatabase.LoadAssetAtPath<SceneAsset>(ScenePath) == null)
            {
                throw new FileNotFoundException("The bootstrap scene is missing.", ScenePath);
            }

            BuildPlayerOptions options = new BuildPlayerOptions
            {
                scenes = new[] { ScenePath },
                locationPathName = output,
                target = BuildTarget.StandaloneWindows64,
                options = BuildOptions.None,
            };
            BuildReport report = BuildPipeline.BuildPlayer(options);
            if (report.summary.result != BuildResult.Succeeded)
            {
                throw new BuildFailedException(
                    "Practice range build failed with result " + report.summary.result + "."
                );
            }

            Debug.Log(
                "Built Athena practice range at " + output +
                " (" + report.summary.totalSize + " bytes)."
            );
        }

        private static string ReadRequiredOption(string name)
        {
            string[] args = Environment.GetCommandLineArgs();
            for (int index = 0; index < args.Length - 1; index++)
            {
                if (string.Equals(args[index], name, StringComparison.Ordinal))
                {
                    string value = args[index + 1];
                    if (!string.IsNullOrWhiteSpace(value) && !value.StartsWith("-"))
                    {
                        return value;
                    }
                    break;
                }
            }
            throw new ArgumentException(name + " <path-to-PracticeRange.exe> is required.");
        }
    }
}
