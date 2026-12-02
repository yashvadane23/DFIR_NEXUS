import React, { useEffect, useRef } from "react";

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  radius: number;
  isCrimson: boolean;
  alpha: number;
  pulsePhase: number;
}

export const ParticleBackground: React.FC = () => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const prefersReducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let animationFrameId = 0;
    let width = (canvas.width = window.innerWidth);
    let height = (canvas.height = window.innerHeight);

    const calcCount = (w: number, h: number) =>
      Math.max(24, Math.min(88, Math.floor((w * h) / 19000)));

    const createParticles = (count: number, w: number, h: number): Particle[] =>
      Array.from({ length: count }, (_, idx) => ({
        x: Math.random() * w,
        y: Math.random() * h,
        vx: (Math.random() - 0.5) * 0.42,
        vy: (Math.random() - 0.5) * 0.42,
        radius: Math.random() * 1.8 + 1.1,
        isCrimson: idx % 3 === 0,
        alpha: Math.random() * 0.45 + 0.3,
        pulsePhase: Math.random() * Math.PI * 2,
      }));

    let particles = createParticles(calcCount(width, height), width, height);

    const handleResize = () => {
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
      particles = createParticles(calcCount(width, height), width, height);
    };
    window.addEventListener("resize", handleResize);

    const maxDist = 145;
    let tick = 0;

    const drawFrame = () => {
      tick += 0.018;
      ctx.clearRect(0, 0, width, height);

      // Subtle atmospheric Wine Ash / Crimson radial backdrop gradients
      const grad = ctx.createRadialGradient(
        width * 0.82,
        height * 0.14,
        20,
        width * 0.82,
        height * 0.14,
        Math.max(width, height) * 0.55
      );
      grad.addColorStop(0, "rgba(220, 20, 60, 0.08)");
      grad.addColorStop(0.5, "rgba(89, 67, 77, 0.05)");
      grad.addColorStop(1, "rgba(9, 9, 11, 0)");
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, width, height);

      for (let i = 0; i < particles.length; i++) {
        const p = particles[i];
        if (!prefersReducedMotion) {
          p.x += p.vx;
          p.y += p.vy;
          if (p.x < 0 || p.x > width) p.vx *= -1;
          if (p.y < 0 || p.y > height) p.vy *= -1;
        }

        const glowBoost = Math.max(0, Math.sin(tick + p.pulsePhase)) * 0.35;
        const alpha = Math.min(0.95, p.alpha + glowBoost);

        ctx.beginPath();
        ctx.arc(p.x, p.y, p.radius, 0, Math.PI * 2);
        if (p.isCrimson) {
          ctx.fillStyle = `rgba(220, 20, 60, ${alpha})`;
          if (glowBoost > 0.25) {
            ctx.shadowBlur = 10;
            ctx.shadowColor = "rgba(220, 20, 60, 0.7)";
          } else {
            ctx.shadowBlur = 0;
          }
        } else {
          ctx.fillStyle = `rgba(89, 67, 77, ${alpha + 0.15})`;
          ctx.shadowBlur = 0;
        }
        ctx.fill();
        ctx.shadowBlur = 0;

        for (let j = i + 1; j < particles.length; j++) {
          const q = particles[j];
          const dx = p.x - q.x;
          const dy = p.y - q.y;
          const dist = Math.sqrt(dx * dx + dy * dy);
          if (dist < maxDist) {
            const lineAlpha = (1 - dist / maxDist) * 0.24;
            ctx.beginPath();
            ctx.moveTo(p.x, p.y);
            ctx.lineTo(q.x, q.y);
            ctx.strokeStyle =
              p.isCrimson || q.isCrimson
                ? `rgba(220, 20, 60, ${lineAlpha})`
                : `rgba(89, 67, 77, ${lineAlpha * 1.25})`;
            ctx.lineWidth = 0.75;
            ctx.stroke();
          }
        }
      }

      if (!prefersReducedMotion) {
        animationFrameId = window.requestAnimationFrame(drawFrame);
      }
    };

    drawFrame();

    return () => {
      window.removeEventListener("resize", handleResize);
      if (animationFrameId) window.cancelAnimationFrame(animationFrameId);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="fixed inset-0 z-0 pointer-events-none select-none"
    />
  );
};
