using UnityEngine;
using UnityEngine.InputSystem;

namespace Athena.PracticeRange
{
    public sealed class RangePlayer : MonoBehaviour
    {
        private PracticeRangeApp app;
        private CharacterController controller;
        private Camera view;
        private RangeWeapon weapon;
        private float pitch;
        private float verticalVelocity;
        private float lastDamageAt;
        private string deviceFamily = "keyboard_mouse";

        public float Health { get; private set; }
        public float Shields { get; private set; }
        public RangeWeapon Weapon { get { return weapon; } }
        public string DeviceFamily { get { return deviceFamily; } }

        public void Initialize(PracticeRangeApp owner, CharacterController character, Camera camera, RangeWeapon playerWeapon)
        {
            app = owner;
            controller = character;
            view = camera;
            weapon = playerWeapon;
            Restore();
            Cursor.lockState = CursorLockMode.Locked;
            Cursor.visible = false;
        }

        public void ResetForDrill(Vector3 position, Quaternion rotation)
        {
            if (controller != null)
            {
                controller.enabled = false;
            }
            transform.position = position;
            transform.rotation = rotation;
            pitch = 0f;
            verticalVelocity = 0f;
            if (view != null)
            {
                view.transform.localRotation = Quaternion.identity;
            }
            if (controller != null)
            {
                controller.enabled = true;
            }
            Restore();
            if (weapon != null)
            {
                weapon.ResetLoadout();
            }
        }

        private void Update()
        {
            if (app == null || app.Director == null || !app.Director.InputAllowed)
            {
                return;
            }

            Vector2 move = ReadMove();
            Vector2 look = ReadLook();
            float lookScale = deviceFamily == "gamepad" ? 115f * Time.deltaTime : 0.08f;
            transform.Rotate(0f, look.x * lookScale, 0f);
            pitch = Mathf.Clamp(pitch - look.y * lookScale, -82f, 82f);
            view.transform.localRotation = Quaternion.Euler(pitch, 0f, 0f);

            Vector3 planar = transform.forward * move.y + transform.right * move.x;
            if (planar.sqrMagnitude > 1f)
            {
                planar.Normalize();
            }
            float speed = IsSprinting() ? 7.5f : 5f;
            if (controller.isGrounded)
            {
                verticalVelocity = -2f;
                if (JumpPressed())
                {
                    verticalVelocity = 6.2f;
                }
            }
            verticalVelocity += Physics.gravity.y * Time.deltaTime;
            controller.Move((planar * speed + Vector3.up * verticalVelocity) * Time.deltaTime);

            if (FirePressed())
            {
                weapon.Fire();
            }
            if (ReloadPressed())
            {
                weapon.Reload();
            }
            if (SwapPressed())
            {
                weapon.Swap();
            }
            if (UsePressed())
            {
                Use();
            }

            if (Time.time - lastDamageAt >= 3f && Shields < 100f)
            {
                Shields = Mathf.Min(100f, Shields + 22f * Time.deltaTime);
            }
        }

        public void Damage(float amount)
        {
            if (!app.Director.InputAllowed || amount <= 0f)
            {
                return;
            }
            lastDamageAt = Time.time;
            float shieldDamage = Mathf.Min(Shields, amount);
            Shields -= shieldDamage;
            Health -= amount - shieldDamage;
            if (Health <= 0f)
            {
                Health = 0f;
                app.Director.PlayerDown();
            }
        }

        public void Restore()
        {
            Health = 100f;
            Shields = 100f;
            lastDamageAt = -100f;
        }

        public bool LookingAt(TargetActor target, float maximumAngle)
        {
            if (target == null)
            {
                return false;
            }
            Vector3 direction = (target.AimPoint - view.transform.position).normalized;
            return Vector3.Angle(view.transform.forward, direction) <= maximumAngle;
        }

        private void Use()
        {
            RaycastHit hit;
            if (!Physics.Raycast(view.transform.position, view.transform.forward, out hit, 3.5f))
            {
                return;
            }
            PickupActor pickup = hit.collider.GetComponentInParent<PickupActor>();
            if (pickup != null)
            {
                pickup.Use(this);
                return;
            }
            SwitchDoor rangeSwitch = hit.collider.GetComponentInParent<SwitchDoor>();
            if (rangeSwitch != null)
            {
                rangeSwitch.Use(this);
            }
        }

        private Vector2 ReadMove()
        {
            Gamepad pad = Gamepad.current;
            if (pad != null && pad.leftStick.ReadValue().sqrMagnitude > 0.01f)
            {
                deviceFamily = "gamepad";
                return pad.leftStick.ReadValue();
            }
            Keyboard keyboard = Keyboard.current;
            Vector2 move = Vector2.zero;
            if (keyboard != null)
            {
                move.x = (keyboard.dKey.isPressed ? 1f : 0f) - (keyboard.aKey.isPressed ? 1f : 0f);
                move.y = (keyboard.wKey.isPressed ? 1f : 0f) - (keyboard.sKey.isPressed ? 1f : 0f);
                if (move.sqrMagnitude > 0f)
                {
                    deviceFamily = "keyboard_mouse";
                }
            }
            return move;
        }

        private Vector2 ReadLook()
        {
            Gamepad pad = Gamepad.current;
            if (pad != null && pad.rightStick.ReadValue().sqrMagnitude > 0.0025f)
            {
                deviceFamily = "gamepad";
                return pad.rightStick.ReadValue();
            }
            Mouse mouse = Mouse.current;
            if (mouse != null)
            {
                Vector2 delta = mouse.delta.ReadValue();
                if (delta.sqrMagnitude > 0f)
                {
                    deviceFamily = "keyboard_mouse";
                }
                return delta;
            }
            return Vector2.zero;
        }

        private bool FirePressed()
        {
            Mouse mouse = Mouse.current;
            Gamepad pad = Gamepad.current;
            return (mouse != null && mouse.leftButton.wasPressedThisFrame)
                || (pad != null && pad.rightTrigger.wasPressedThisFrame);
        }

        private bool UsePressed()
        {
            Keyboard keyboard = Keyboard.current;
            Gamepad pad = Gamepad.current;
            return (keyboard != null && keyboard.eKey.wasPressedThisFrame)
                || (pad != null && pad.buttonWest.wasPressedThisFrame);
        }

        private bool ReloadPressed()
        {
            Keyboard keyboard = Keyboard.current;
            Gamepad pad = Gamepad.current;
            return (keyboard != null && keyboard.rKey.wasPressedThisFrame)
                || (pad != null && pad.buttonNorth.wasPressedThisFrame);
        }

        private bool SwapPressed()
        {
            Keyboard keyboard = Keyboard.current;
            Gamepad pad = Gamepad.current;
            return (keyboard != null && keyboard.qKey.wasPressedThisFrame)
                || (pad != null && pad.buttonSouth.wasPressedThisFrame);
        }

        private bool JumpPressed()
        {
            Keyboard keyboard = Keyboard.current;
            Gamepad pad = Gamepad.current;
            return (keyboard != null && keyboard.spaceKey.wasPressedThisFrame)
                || (pad != null && pad.rightShoulder.wasPressedThisFrame);
        }

        private bool IsSprinting()
        {
            Keyboard keyboard = Keyboard.current;
            Gamepad pad = Gamepad.current;
            return (keyboard != null && keyboard.leftShiftKey.isPressed)
                || (pad != null && pad.leftStickButton.isPressed);
        }
    }
}
