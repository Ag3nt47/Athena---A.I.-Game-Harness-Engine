using System.Collections.Generic;
using UnityEngine;

namespace Athena.PracticeRange
{
    public sealed class WaypointCourse : MonoBehaviour, ITruthObject
    {
        private PracticeRangeApp app;
        private WaypointCourse owner;
        private Renderer barRenderer;
        private int index;
        private int total;
        private int current;
        private bool isGate;
        private bool configured;
        private readonly List<WaypointCourse> gates = new List<WaypointCourse>();

        public string TruthId { get; private set; }
        public string TruthKind { get { return "waypoint"; } }
        public Renderer TruthRenderer { get { return barRenderer; } }
        public bool TruthActive { get { return configured && isGate && isActiveAndEnabled; } }

        public void ConfigureOwner(PracticeRangeApp range)
        {
            app = range;
            owner = this;
            current = 0;
            configured = true;
        }

        public void ConfigureGate(PracticeRangeApp range, WaypointCourse course, int gateIndex, int gateTotal, string identifier, Renderer bar)
        {
            app = range;
            owner = course;
            index = gateIndex;
            total = gateTotal;
            TruthId = identifier;
            barRenderer = bar;
            isGate = true;
            configured = true;
            owner.gates.Add(this);
            TruthRecorder.Register(this);
            if (index > 0)
            {
                gameObject.SetActive(false);
            }
        }

        private void OnEnable()
        {
            if (configured && isGate)
            {
                TruthRecorder.Register(this);
            }
        }

        private void OnDisable()
        {
            TruthRecorder.Unregister(this);
        }

        private void OnTriggerEnter(Collider other)
        {
            if (!isGate || owner == null || other.GetComponentInParent<RangePlayer>() == null)
            {
                return;
            }
            if (index != owner.current)
            {
                return;
            }
            owner.current++;
            gameObject.SetActive(false);
            Transform next = null;
            if (owner.current < owner.gates.Count)
            {
                WaypointCourse nextGate = owner.gates[owner.current];
                nextGate.gameObject.SetActive(true);
                next = nextGate.transform;
            }
            app.Director.NotifyWaypoint(owner.current, total, next);
        }
    }
}
