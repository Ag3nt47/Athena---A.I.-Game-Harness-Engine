using UnityEngine;

namespace Athena.PracticeRange
{
    public sealed class PickupActor : MonoBehaviour, ITruthObject
    {
        private PracticeRangeApp app;
        private Renderer visual;
        private bool configured;

        public string TruthId { get; private set; }
        public string TruthKind { get; private set; }
        public Renderer TruthRenderer { get { return visual; } }
        public bool TruthActive { get { return configured && isActiveAndEnabled; } }

        public void Configure(PracticeRangeApp owner, string identifier, string itemKind)
        {
            app = owner;
            TruthId = identifier;
            TruthKind = itemKind;
            visual = GetComponent<Renderer>();
            configured = true;
            TruthRecorder.Register(this);
        }

        private void OnDisable()
        {
            TruthRecorder.Unregister(this);
        }

        public void Use(RangePlayer player)
        {
            if (!configured || !app.Director.InputAllowed)
            {
                return;
            }
            player.Weapon.Give(TruthKind);
            gameObject.SetActive(false);
        }
    }
}
