using UnityEngine;

namespace Athena.PracticeRange
{
    public sealed class SwitchDoor : MonoBehaviour, ITruthObject
    {
        private PracticeRangeApp app;
        private Renderer visual;
        private Transform door;
        private Vector3 closedPosition;
        private Vector3 openPosition;
        private SwitchDoor owner;
        private bool isExit;
        private bool open;
        private bool configured;

        public string TruthId { get; private set; }
        public string TruthKind { get { return "switch"; } }
        public Renderer TruthRenderer { get { return visual; } }
        public bool TruthActive { get { return configured && !isExit && isActiveAndEnabled; } }

        public void Configure(PracticeRangeApp range, string identifier, Transform doorTransform)
        {
            app = range;
            TruthId = identifier;
            visual = GetComponent<Renderer>();
            door = doorTransform;
            closedPosition = door.position;
            openPosition = closedPosition + Vector3.up * 4.5f;
            configured = true;
            TruthRecorder.Register(this);
        }

        public void ConfigureExit(PracticeRangeApp range, SwitchDoor switchOwner)
        {
            app = range;
            owner = switchOwner;
            isExit = true;
            configured = true;
        }

        private void OnDisable()
        {
            TruthRecorder.Unregister(this);
        }

        private void Update()
        {
            if (!configured || isExit || door == null)
            {
                return;
            }
            Vector3 destination = open ? openPosition : closedPosition;
            door.position = Vector3.MoveTowards(door.position, destination, 5f * Time.deltaTime);
        }

        public void Use(RangePlayer player)
        {
            if (!configured || isExit || open || !app.Director.InputAllowed)
            {
                return;
            }
            open = true;
            app.Director.NotifySwitchUsed();
        }

        private void OnTriggerEnter(Collider other)
        {
            if (isExit && owner != null && owner.open && other.GetComponentInParent<RangePlayer>() != null)
            {
                app.Director.NotifyDoorCrossed();
            }
        }
    }
}
