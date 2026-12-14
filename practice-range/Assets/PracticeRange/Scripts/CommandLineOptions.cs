using System;
using System.Globalization;
using System.IO;

namespace Athena.PracticeRange
{
    public sealed class CommandLineOptions
    {
        public string DrillName { get; private set; }
        public bool AutoStart { get; private set; }
        public int Seed { get; private set; }
        public bool Randomize { get; private set; }
        public bool CaptureFrames { get; private set; }
        public int FrameRate { get; private set; }
        public string OutputDirectory { get; private set; }
        public int TruthPort { get; private set; }

        private CommandLineOptions()
        {
            DrillName = "look";
            Seed = 1337;
            FrameRate = 5;
            TruthPort = 42680;
        }

        public static CommandLineOptions Parse(string[] arguments)
        {
            CommandLineOptions options = new CommandLineOptions();
            for (int index = 0; index < arguments.Length; index++)
            {
                string argument = arguments[index];
                switch (argument)
                {
                    case "-drill":
                        options.DrillName = RequiredValue(arguments, ref index, argument);
                        break;
                    case "-auto":
                        options.AutoStart = true;
                        break;
                    case "-seed":
                        options.Seed = ParseInt(RequiredValue(arguments, ref index, argument), argument);
                        break;
                    case "-frames":
                        options.CaptureFrames = true;
                        if (index + 1 < arguments.Length && !arguments[index + 1].StartsWith("-", StringComparison.Ordinal))
                        {
                            int requested = ParseInt(arguments[++index], argument);
                            options.FrameRate = Math.Max(1, Math.Min(30, requested));
                        }
                        break;
                    case "-randomize":
                        options.Randomize = true;
                        break;
                    case "-output":
                        options.OutputDirectory = RequiredValue(arguments, ref index, argument);
                        break;
                    case "-truth-port":
                        options.TruthPort = ParseInt(RequiredValue(arguments, ref index, argument), argument);
                        if (options.TruthPort < 0 || options.TruthPort > 65535)
                        {
                            throw new ArgumentOutOfRangeException(argument, "truth port must be between 0 and 65535");
                        }
                        break;
                }
            }

            if (!DrillDirector.IsKnownDrill(options.DrillName))
            {
                throw new ArgumentException("unknown practice drill: " + options.DrillName, "-drill");
            }
            if (!string.IsNullOrWhiteSpace(options.OutputDirectory))
            {
                options.OutputDirectory = Path.GetFullPath(options.OutputDirectory);
            }
            return options;
        }

        private static string RequiredValue(string[] arguments, ref int index, string argument)
        {
            if (index + 1 >= arguments.Length)
            {
                throw new ArgumentException(argument + " requires a value", argument);
            }
            return arguments[++index];
        }

        private static int ParseInt(string value, string argument)
        {
            int parsed;
            if (!int.TryParse(value, NumberStyles.Integer, CultureInfo.InvariantCulture, out parsed))
            {
                throw new ArgumentException(argument + " requires an integer", argument);
            }
            return parsed;
        }
    }
}
