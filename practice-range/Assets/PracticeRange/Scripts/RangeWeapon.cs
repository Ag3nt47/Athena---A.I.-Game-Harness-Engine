using UnityEngine;

namespace Athena.PracticeRange
{
    public sealed class RangeWeapon : MonoBehaviour
    {
        private PracticeRangeApp app;
        private RangePlayer player;
        private Camera view;
        private bool hasLauncher;

        public string WeaponName { get; private set; }
        public int Magazine { get; private set; }
        public int Reserve { get; private set; }

        public void Initialize(PracticeRangeApp owner, RangePlayer rangePlayer, Camera camera)
        {
            app = owner;
            player = rangePlayer;
            view = camera;
            ResetLoadout();
        }

        public void ResetLoadout()
        {
            WeaponName = "Rifle";
            Magazine = 24;
            Reserve = 96;
            hasLauncher = false;
        }

        public void SetAmmo(int magazine, int reserve)
        {
            Magazine = Mathf.Max(0, magazine);
            Reserve = Mathf.Max(0, reserve);
        }

        public void Fire()
        {
            if (!app.Director.InputAllowed || Magazine <= 0)
            {
                return;
            }
            Magazine--;
            app.Director.RecordShot();
            RaycastHit hit;
            if (!Physics.Raycast(view.transform.position, view.transform.forward, out hit, 120f))
            {
                return;
            }
            TargetActor target = hit.collider.GetComponentInParent<TargetActor>();
            if (target != null)
            {
                bool counted = target.ReceiveHit(hit.collider, WeaponName == "Launcher" ? 3f : 1f);
                if (counted)
                {
                    app.Director.RecordHit(target.IsAlly);
                }
            }
        }

        public void Reload()
        {
            int capacity = WeaponName == "Launcher" ? 2 : 24;
            int needed = capacity - Magazine;
            int moved = Mathf.Min(needed, Reserve);
            Magazine += moved;
            Reserve -= moved;
            app.Director.NotifyWeaponAction("reload");
        }

        public void Swap()
        {
            if (!hasLauncher)
            {
                return;
            }
            if (WeaponName == "Rifle")
            {
                WeaponName = "Launcher";
                Magazine = Mathf.Min(Magazine, 2);
                Reserve = Mathf.Min(Reserve, 6);
            }
            else
            {
                WeaponName = "Rifle";
                Magazine = Mathf.Max(Magazine, 12);
                Reserve = Mathf.Max(Reserve, 48);
            }
            app.Director.NotifyWeaponAction("swap");
        }

        public void Give(string itemKind)
        {
            switch (itemKind)
            {
                case "rifle":
                    WeaponName = "Rifle";
                    Magazine = 24;
                    Reserve = Mathf.Max(Reserve, 96);
                    break;
                case "launcher":
                    hasLauncher = true;
                    WeaponName = "Launcher";
                    Magazine = 2;
                    Reserve = 6;
                    break;
                case "ammo":
                    Reserve += WeaponName == "Launcher" ? 4 : 48;
                    break;
            }
            app.Director.NotifyWeaponAction("pickup_" + itemKind);
        }
    }
}
