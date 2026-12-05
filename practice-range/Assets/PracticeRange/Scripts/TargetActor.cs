using System.Collections;
using UnityEngine;

namespace Athena.PracticeRange
{
    public sealed class TargetActor : MonoBehaviour, ITruthObject
    {
        private PracticeRangeApp app;
        private Renderer bodyRenderer;
        private Collider weakPoint;
        private Vector3 origin;
        private Vector3 orbitCenter;
        private string motion;
        private float motionPhase;
        private float health;
        private float nextAttack;
        private bool configured;
        private Color baseColor;
        private Coroutine flashRoutine;

        public string TruthId { get; private set; }
        public string TruthKind { get; private set; }
        public Renderer TruthRenderer { get { return bodyRenderer; } }
        public bool TruthActive { get { return configured && isActiveAndEnabled; } }
        public bool IsAlly { get { return TruthKind == "ally"; } }
        public Vector3 AimPoint { get { return bodyRenderer == null ? transform.position : bodyRenderer.bounds.center; } }

        public void Configure(
            PracticeRangeApp owner,
            string identifier,
            string kind,
            string motionPattern,
            float phase)
        {
            app = owner;
            TruthId = identifier;
            TruthKind = kind;
            motion = motionPattern;
            motionPhase = phase;
            bodyRenderer = GetComponent<Renderer>();
            baseColor = bodyRenderer == null ? Color.white : bodyRenderer.material.color;
            origin = transform.position;
            orbitCenter = origin;
            health = kind == "heavy" ? 6f : (kind == "light" ? 2f : 1f);

            if (kind == "heavy")
            {
                GameObject weak = owner.Builder.CreateBlock(
                    identifier + " Rear Weak Point",
                    Vector3.zero,
                    new Vector3(0.55f, 0.55f, 0.3f),
                    new Color(1f, 0.42f, 0.05f),
                    transform);
                weak.transform.localPosition = new Vector3(0f, 0.35f, -0.72f);
                weakPoint = weak.GetComponent<Collider>();
            }
            configured = true;
            TruthRecorder.Register(this);
        }

        private void OnEnable()
        {
            if (configured)
            {
                TruthRecorder.Register(this);
            }
        }

        private void OnDisable()
        {
            TruthRecorder.Unregister(this);
        }

        private void Update()
        {
            if (!configured || app == null || !app.Director.InputAllowed)
            {
                return;
            }
            float elapsed = app.Director.DrillElapsed;
            switch (motion)
            {
                case "strafe":
                    transform.position = origin + Vector3.right * Mathf.Sin(elapsed * 1.6f + motionPhase) * 4f;
                    break;
                case "patrol":
                    transform.position = origin + Vector3.forward * Mathf.PingPong(elapsed * 2.2f + motionPhase, 7f);
                    break;
                case "orbit":
                    float angle = elapsed * 0.85f + motionPhase;
                    transform.position = orbitCenter + new Vector3(Mathf.Sin(angle) * 4f, 0f, Mathf.Cos(angle) * 4f);
                    break;
                case "approach":
                    Vector3 target = app.Builder.Player.transform.position;
                    Vector3 direction = target - transform.position;
                    direction.y = 0f;
                    if (direction.magnitude > 3f)
                    {
                        transform.position += direction.normalized * 1.8f * Time.deltaTime;
                    }
                    break;
            }

            if ((TruthKind == "light" || TruthKind == "fast" || TruthKind == "heavy")
                && app.Director.EnemiesShootBack && Time.time >= nextAttack)
            {
                nextAttack = Time.time + (TruthKind == "fast" ? 0.8f : 1.2f);
                Vector3 toPlayer = app.Builder.Player.transform.position + Vector3.up - AimPoint;
                RaycastHit hit;
                if (Physics.Raycast(AimPoint, toPlayer.normalized, out hit, 35f)
                    && hit.collider.GetComponentInParent<RangePlayer>() != null)
                {
                    app.Builder.Player.Damage(TruthKind == "heavy" ? 16f : 9f);
                }
            }
        }

        public bool ReceiveHit(Collider hitCollider, float damage)
        {
            if (!configured || TruthKind == "look_marker")
            {
                return false;
            }
            if (IsAlly)
            {
                Flash(new Color(1f, 0.85f, 0.1f));
                return true;
            }
            if (TruthKind == "heavy" && hitCollider != weakPoint)
            {
                Flash(new Color(0.55f, 0.08f, 0.08f));
                return true;
            }
            health -= damage;
            Flash(Color.white);
            if (health <= 0f)
            {
                app.Director.TargetDefeated(this);
                gameObject.SetActive(false);
            }
            return true;
        }

        private void Flash(Color color)
        {
            if (bodyRenderer != null)
            {
                if (flashRoutine != null)
                {
                    StopCoroutine(flashRoutine);
                }
                flashRoutine = StartCoroutine(FlashBriefly(color));
            }
        }

        private IEnumerator FlashBriefly(Color color)
        {
            bodyRenderer.material.color = color;
            yield return new WaitForSecondsRealtime(0.08f);
            if (bodyRenderer != null)
            {
                bodyRenderer.material.color = baseColor;
            }
            flashRoutine = null;
        }
    }
}
