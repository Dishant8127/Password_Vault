import React, { useRef, useMemo } from 'react';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import { Text, Float, useTexture, RoundedBox } from '@react-three/drei';

interface VaultModelProps {
  isOpen: boolean;
  onToggle: () => void;
  isHovered: boolean;
}

/* ------------------------------------------------------------------ */
/*  Dimensions – derived from logo.png (box part is 1.148 : 1)          */
/* ------------------------------------------------------------------ */
const DOOR_W = 3.2;
const DOOR_H = DOOR_W / 1.1484; // ≈ 2.786
const DOOR_DEPTH = 0.16; // flat part of the slab
const BEVEL = 0.04;
const DOOR_TOTAL = DOOR_DEPTH + BEVEL * 2; // 0.24
const BODY_DEPTH = 1.15;
const WALL = 0.16;
const CORNER_R = 0.34; // matches the rounded corners of the logo
const BODY_R = CORNER_R - 0.05;
const INNER_R = 0.1;
const SHELL_BEVEL = 0.025;

/* Hinge layout – y-ranges measured from the painted hinges in vault_logo.png so the 3D barrels sit exactly
   behind them. The upper knuckle of each hinge swings with the door, the lower one is fixed to the body. */
const HINGE_R = 0.075;
const HINGES = [
  { top: 0.825, split: 0.58, bottom: 0.376 },
  { top: -0.446, split: -0.69, bottom: -0.905 },
];
const HINGE_GAP = 0.008;

/* Open pose – tuned so the door, body and feet always stay inside the canvas
   (checked for every mouse position / orbit angle). */
const OPEN_ANGLE = 1.35; // door swing (rad)
const OPEN_SCALE = 0.82; // gentle scale adjustment
const OPEN_SHIFT_X = -0.32; // subtle shift left to balance open door
const OPEN_TURN = 0.0; // vault stays completely straight facing front

const BASE: string = (import.meta as any).env?.BASE_URL ?? '/';

function roundedRect(w: number, h: number, r: number): THREE.Shape {
  const s = new THREE.Shape();
  const x = -w / 2;
  const y = -h / 2;
  s.moveTo(x + r, y);
  s.lineTo(x + w - r, y);
  s.quadraticCurveTo(x + w, y, x + w, y + r);
  s.lineTo(x + w, y + h - r);
  s.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  s.lineTo(x + r, y + h);
  s.quadraticCurveTo(x, y + h, x, y + h - r);
  s.lineTo(x, y + r);
  s.quadraticCurveTo(x, y, x + r, y);
  return s;
}


/** Procedural hammered-copper bump map (small dimples), so the body matches the logo's texture. */
function createHammeredTexture(): THREE.CanvasTexture {
  const size = 256;
  const c = document.createElement('canvas');
  c.width = c.height = size;
  const g = c.getContext('2d')!;
  g.fillStyle = '#808080';
  g.fillRect(0, 0, size, size);
  let seed = 7;
  const rnd = () => {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  };
  for (let i = 0; i < 200; i++) {
    const x = rnd() * size;
    const y = rnd() * size;
    const r = 12 + rnd() * 26;
    for (const ox of [-size, 0, size]) {
      for (const oy of [-size, 0, size]) {
        const gr = g.createRadialGradient(x + ox, y + oy, 0, x + ox, y + oy, r);
        gr.addColorStop(0, 'rgba(40,40,40,0.55)');
        gr.addColorStop(0.7, 'rgba(150,150,150,0.25)');
        gr.addColorStop(1, 'rgba(220,220,220,0.0)');
        g.fillStyle = gr;
        g.beginPath();
        g.arc(x + ox, y + oy, r, 0, Math.PI * 2);
        g.fill();
      }
    }
  }
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(0.9, 0.9);
  t.anisotropy = 4;
  return t;
}

function createGlowTexture(): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const g = c.getContext('2d')!;
  const gr = g.createRadialGradient(64, 64, 0, 64, 64, 90);
  gr.addColorStop(0, '#3a2416');
  gr.addColorStop(0.55, '#150d09');
  gr.addColorStop(1, '#070504');
  g.fillStyle = gr;
  g.fillRect(0, 0, 256, 256);
  return new THREE.CanvasTexture(c);
}

interface KnuckleProps {
  yTop: number;
  yBottom: number;
  material: THREE.Material;
  ringMaterial: THREE.Material;
  capTop?: boolean;
  capBottom?: boolean;
}

/** One hinge knuckle: a barrel with bevelled end rings and an optional pin head. Centered on the hinge axis. */
const Knuckle: React.FC<KnuckleProps> = ({ yTop, yBottom, material, ringMaterial, capTop, capBottom }) => {
  const h = yTop - yBottom;
  const cy = (yTop + yBottom) / 2;
  return (
    <group position={[0, cy, 0]}>
      <mesh material={material}>
        <cylinderGeometry args={[HINGE_R, HINGE_R, h, 36]} />
      </mesh>
      {[h / 2, -h / 2].map((y) => (
        <mesh key={y} position={[0, y, 0]} rotation={[Math.PI / 2, 0, 0]} material={ringMaterial}>
          <torusGeometry args={[HINGE_R, 0.011, 10, 36]} />
        </mesh>
      ))}
      {capTop && (
        <mesh position={[0, h / 2 + 0.018, 0]} material={ringMaterial}>
          <cylinderGeometry args={[0.052, 0.062, 0.036, 28]} />
        </mesh>
      )}
      {capBottom && (
        <mesh position={[0, -h / 2 - 0.018, 0]} material={ringMaterial}>
          <cylinderGeometry args={[0.062, 0.052, 0.036, 28]} />
        </mesh>
      )}
    </group>
  );
};

export const VaultModel: React.FC<VaultModelProps> = ({ isOpen, onToggle, isHovered }) => {
  const groupRef = useRef<THREE.Group>(null);
  const doorPivotRef = useRef<THREE.Group>(null);
  const coreGlowRef = useRef<THREE.PointLight>(null);
  const keyholeGlowRef = useRef<THREE.PointLight>(null);
  const coreSpinRef = useRef<THREE.Group>(null);
  const cursorLightRef = useRef<THREE.PointLight>(null);
  const interiorLightRef = useRef<THREE.PointLight>(null);
  const faceMatRef = useRef<THREE.MeshStandardMaterial>(null);

  const doorAngle = useRef(0);
  const openAmount = useRef(0);

  // Your logo, used as the real door face
  const [logoTex, bumpTex] = useTexture([`${BASE}vault_logo.png`, `${BASE}vault_bump.jpg`]) as THREE.Texture[];
  useMemo(() => {
    logoTex.colorSpace = THREE.SRGBColorSpace;
    logoTex.anisotropy = 4;
    logoTex.needsUpdate = true;
    bumpTex.anisotropy = 4;
    bumpTex.needsUpdate = true;
  }, [logoTex, bumpTex]);

  // Door slab (thick rounded copper plate sitting behind the logo face)
  const doorGeometry = useMemo(() => {
    const shape = roundedRect(DOOR_W - BEVEL * 2 - 0.03, DOOR_H - BEVEL * 2 - 0.03, CORNER_R);
    const g = new THREE.ExtrudeGeometry(shape, {
      depth: DOOR_DEPTH,
      bevelEnabled: true,
      bevelThickness: BEVEL,
      bevelSize: BEVEL,
      bevelSegments: 4,
      curveSegments: 12,
    });
    g.center();
    return g;
  }, []);

  const bodyW = DOOR_W - 0.1;
  const bodyH = DOOR_H - 0.1;
  const SHELL_DEPTH = BODY_DEPTH - 0.08;

  // Hollow, rounded, bevelled copper shell – same corner language as the door
  const shellGeometry = useMemo(() => {
    const shape = roundedRect(bodyW - SHELL_BEVEL * 2, bodyH - SHELL_BEVEL * 2, BODY_R);
    shape.holes.push(roundedRect(bodyW - WALL * 2, bodyH - WALL * 2, INNER_R));
    const g = new THREE.ExtrudeGeometry(shape, {
      depth: SHELL_DEPTH,
      bevelEnabled: true,
      bevelThickness: SHELL_BEVEL,
      bevelSize: SHELL_BEVEL,
      bevelSegments: 3,
      curveSegments: 16,
    });
    g.translate(0, 0, -SHELL_DEPTH);
    return g;
  }, [bodyW, bodyH, SHELL_DEPTH]);

  const backGeometry = useMemo(() => {
    const g = new THREE.ExtrudeGeometry(roundedRect(bodyW - SHELL_BEVEL * 2, bodyH - SHELL_BEVEL * 2, BODY_R), {
      depth: 0.06,
      bevelEnabled: true,
      bevelThickness: SHELL_BEVEL,
      bevelSize: SHELL_BEVEL,
      bevelSegments: 3,
      curveSegments: 16,
    });
    g.center();
    return g;
  }, [bodyW, bodyH]);

  const innerGeometry = useMemo(() => {
    const w = bodyW - WALL * 2 - 0.02;
    const h = bodyH - WALL * 2 - 0.02;
    const g = new THREE.ShapeGeometry(roundedRect(w, h, INNER_R), 24);
    const pos = g.attributes.position;
    const uv = g.attributes.uv;
    for (let i = 0; i < pos.count; i++) {
      uv.setXY(i, pos.getX(i) / w + 0.5, pos.getY(i) / h + 0.5);
    }
    uv.needsUpdate = true;
    return g;
  }, [bodyW, bodyH]);

  const backPanelGeometry = useMemo(
    () => new THREE.ShapeGeometry(roundedRect(DOOR_W - 0.5, DOOR_H - 0.5, 0.22), 24),
    []
  );
  const hammered = useMemo(() => createHammeredTexture(), []);
  const glowTex = useMemo(() => createGlowTexture(), []);

  const shellMat = useMemo(
    () =>
      new THREE.MeshPhysicalMaterial({
        color: '#a85f3b',
        metalness: 0.92,
        roughness: 0.36,
        bumpMap: hammered,
        bumpScale: 2.2,
        clearcoat: 0.35,
        clearcoatRoughness: 0.4,
        envMapIntensity: 1.2,
      }),
    [hammered]
  );
  const innerMat = useMemo(
    () => new THREE.MeshStandardMaterial({ map: glowTex, roughness: 0.8, metalness: 0.3 }),
    [glowTex]
  );

  const copperDark = useMemo(
    () => new THREE.MeshPhysicalMaterial({ color: '#8a4a30', roughness: 0.34, metalness: 0.94, bumpMap: hammered, bumpScale: 1.4, clearcoat: 0.3, clearcoatRoughness: 0.35, envMapIntensity: 1.5 }),
    [hammered]
  );
  const copperBody = useMemo(
    () => new THREE.MeshStandardMaterial({ color: '#a05a3b', roughness: 0.38, metalness: 0.92 }),
    []
  );
  const hingeMat = useMemo(
    () => new THREE.MeshStandardMaterial({ color: '#b06a45', roughness: 0.3, metalness: 0.9, bumpMap: hammered, bumpScale: 0.4, envMapIntensity: 1.5 }),
    [hammered]
  );
  const hingeDark = useMemo(
    () => new THREE.MeshStandardMaterial({ color: '#6e3a24', roughness: 0.45, metalness: 0.85, envMapIntensity: 1.2 }),
    []
  );
  const bronzePanel = useMemo(
    () => new THREE.MeshStandardMaterial({ color: '#5a2c1c', roughness: 0.5, metalness: 0.85, bumpMap: hammered, bumpScale: 0.8, envMapIntensity: 1.3 }),
    [hammered]
  );
  const bronze = useMemo(
    () => new THREE.MeshStandardMaterial({ color: '#b98a5c', roughness: 0.3, metalness: 0.95 }),
    []
  );
  const interiorMat = useMemo(
    () => new THREE.MeshStandardMaterial({ color: '#1a0f12', roughness: 0.55, metalness: 0.7 }),
    []
  );
  const cyanNeon = useMemo(() => new THREE.MeshBasicMaterial({ color: '#ffc58a' }), []);
  const purpleNeon = useMemo(() => new THREE.MeshBasicMaterial({ color: '#fff1d6' }), []);

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;

    // door animation
    const targetDoor = isOpen ? OPEN_ANGLE : 0;
    doorAngle.current = THREE.MathUtils.damp(doorAngle.current, targetDoor, 3.5, delta);
    openAmount.current = doorAngle.current / OPEN_ANGLE;
    if (doorPivotRef.current) doorPivotRef.current.rotation.y = doorAngle.current;

    // whole vault: gentle sway + mouse tilt + turn slightly when open so the door swings clear.
    // It also scales down / slides left while open so nothing is ever clipped by the canvas.
    if (groupRef.current) {
      const o = openAmount.current;
      const sway = Math.sin(t * 0.6) * 0.12;
      const px = isHovered ? THREE.MathUtils.clamp(state.pointer.x, -1, 1) : 0;
      const py = isHovered ? THREE.MathUtils.clamp(state.pointer.y, -1, 1) : 0;
      const targetY = (px * Math.PI) / 12 + sway + o * OPEN_TURN;
      const targetX = (-py * Math.PI) / 14;
      groupRef.current.rotation.y = THREE.MathUtils.lerp(groupRef.current.rotation.y, targetY, 0.08);
      groupRef.current.rotation.x = THREE.MathUtils.lerp(groupRef.current.rotation.x, targetX, 0.08);
      groupRef.current.position.y = Math.sin(t * 0.9) * 0.05;
      groupRef.current.position.x = OPEN_SHIFT_X * o;
      groupRef.current.scale.setScalar(1 - (1 - OPEN_SCALE) * o);
    }

    // a warm light that follows the cursor so the hammered copper catches live highlights
    if (cursorLightRef.current) {
      const l = cursorLightRef.current;
      const px = isHovered ? THREE.MathUtils.clamp(state.pointer.x, -1, 1) : 0;
      const py = isHovered ? THREE.MathUtils.clamp(state.pointer.y, -1, 1) : 0;
      l.position.x = THREE.MathUtils.lerp(l.position.x, px * 2.6, 0.08);
      l.position.y = THREE.MathUtils.lerp(l.position.y, py * 1.8 + 0.4, 0.08);
      l.intensity = THREE.MathUtils.lerp(l.intensity, isHovered ? 3.2 : 1.4, 0.08);
    }
    // soft emissive lift on the door face while hovered
    if (faceMatRef.current) {
      faceMatRef.current.emissiveIntensity = THREE.MathUtils.lerp(faceMatRef.current.emissiveIntensity, isHovered && !isOpen ? 0.22 : 0.05, 0.1);
    }
    // light that fills the inside of the vault once the door is open
    if (interiorLightRef.current) {
      interiorLightRef.current.intensity = THREE.MathUtils.lerp(interiorLightRef.current.intensity, isOpen ? 2.4 : 0, 0.08);
    }

    if (coreSpinRef.current) {
      coreSpinRef.current.rotation.y += delta * (isOpen ? 1.6 : 0.5);
      coreSpinRef.current.rotation.x += delta * 0.3;
    }

    if (coreGlowRef.current) {
      const target = isOpen ? 3.2 + Math.sin(t * 4) * 0.7 : 0.4;
      coreGlowRef.current.intensity = THREE.MathUtils.lerp(coreGlowRef.current.intensity, target, 0.1);
    }
    // cyan glow that leaks from the keyhole when hovered
    if (keyholeGlowRef.current) {
      const target = isHovered && !isOpen ? 1.6 : 0;
      keyholeGlowRef.current.intensity = THREE.MathUtils.lerp(keyholeGlowRef.current.intensity, target, 0.12);
    }
  });

  const hingeX = DOOR_W / 2 - 0.05;

  return (
    <group ref={groupRef} onClick={onToggle}>
      {/* live highlight that tracks the cursor + light that fills the inside when open */}
      <pointLight ref={cursorLightRef} position={[0, 0.4, 3.4]} color="#ffd9b0" intensity={1.4} distance={9} decay={1.6} />
      <pointLight ref={interiorLightRef} position={[0, 0.2, -0.5]} color="#ffb27a" intensity={0} distance={4.5} decay={1.4} />
      {/* ============ BODY (hollow rounded shell behind the door) ============ */}
      {(() => {
        const frontZ = -DOOR_TOTAL / 2 - SHELL_BEVEL - 0.005;
        const backZ = frontZ - SHELL_DEPTH - SHELL_BEVEL;
        const coreZ = frontZ - SHELL_DEPTH / 2;
        return (
          <>
            <mesh geometry={shellGeometry} material={shellMat} position={[0, 0, frontZ]} />
            <mesh geometry={backGeometry} material={shellMat} position={[0, 0, backZ + 0.03]} />
            <mesh geometry={innerGeometry} material={innerMat} position={[0, 0, backZ + 0.095]} />

            {/* Glowing data core inside the vault */}
            <group position={[0, 0, coreZ]}>
              <group ref={coreSpinRef}>
                <mesh material={cyanNeon}>
                  <octahedronGeometry args={[0.26, 0]} />
                </mesh>
                <mesh rotation={[Math.PI / 4, 0, 0]} material={purpleNeon}>
                  <torusGeometry args={[0.52, 0.012, 16, 64]} />
                </mesh>
                <mesh rotation={[-Math.PI / 4, Math.PI / 3, 0]} material={cyanNeon}>
                  <torusGeometry args={[0.72, 0.012, 16, 64]} />
                </mesh>
              </group>
              <Float speed={2} rotationIntensity={0.2} floatIntensity={0.3}>
                <Text position={[0, 0.95, 0.1]} fontSize={0.11} letterSpacing={0.12} color="#ffd2a3" anchorX="center" anchorY="middle">
                  ARGON2ID
                </Text>
              </Float>
              <Float speed={2.4} rotationIntensity={0.2} floatIntensity={0.3}>
                <Text position={[0, -0.95, 0.1]} fontSize={0.09} letterSpacing={0.12} color="#f0b98c" anchorX="center" anchorY="middle">
                  SECRET KEY SEALED
                </Text>
              </Float>
              <pointLight ref={coreGlowRef} color="#ffb27a" intensity={0.4} distance={6} />
            </group>
          </>
        );
      })()}

      {/* ============ HINGES (fixed half, bolted to the body) ============ */}
      {HINGES.map((h) => {
        const yTop = h.split - HINGE_GAP;
        const yMid = (h.top + h.bottom) / 2;
        const len = h.top - h.bottom;
        return (
          <group key={h.top} position={[hingeX, 0, 0]}>
            <Knuckle yTop={yTop} yBottom={h.bottom} material={hingeMat} ringMaterial={hingeDark} capBottom />
            {/* leaf plate screwed onto the side wall of the body */}
            <RoundedBox args={[0.045, len, 0.62]} radius={0.016} smoothness={3} position={[0.02, yMid, -0.31]} material={hingeMat} />
            {[-0.2, -0.5].map((z) =>
              [h.top - 0.07, h.bottom + 0.07].map((y) => (
                <mesh key={`${z}${y}`} position={[0.047, y, z]} rotation={[0, 0, Math.PI / 2]} material={hingeDark}>
                  <cylinderGeometry args={[0.03, 0.03, 0.02, 20]} />
                </mesh>
              ))
            )}
          </group>
        );
      })}

      {/* ============ FEET ============ */}
      {[-1.05, 1.05].map((x) => (
        <group key={x} position={[x, -DOOR_H / 2 - 0.02, -0.6]}>
          <mesh material={copperDark}>
            <cylinderGeometry args={[0.19, 0.23, 0.2, 40]} />
          </mesh>
          <mesh position={[0, 0.1, 0]} material={bronze}>
            <cylinderGeometry args={[0.19, 0.19, 0.03, 40]} />
          </mesh>
        </group>
      ))}

      {/* ============ DOOR (hinged on the right, like in the logo) ============ */}
      <group ref={doorPivotRef} position={[hingeX, 0, 0]}>
        <group position={[-hingeX, 0, 0]}>
          {/* thick copper slab */}
          <mesh geometry={doorGeometry} material={copperDark} />

          {/* inner side of the door – what you see once it is swung open */}
          <mesh geometry={backPanelGeometry} material={bronzePanel} position={[0, 0, -DOOR_TOTAL / 2 - 0.004]} rotation={[0, Math.PI, 0]} />
          <mesh position={[0, 0, -DOOR_TOTAL / 2 - 0.03]} rotation={[Math.PI / 2, 0, 0]} material={bronze}>
            <cylinderGeometry args={[0.5, 0.5, 0.05, 48]} />
          </mesh>
          <mesh position={[0, 0, -DOOR_TOTAL / 2 - 0.06]} rotation={[Math.PI / 2, 0, 0]} material={copperDark}>
            <cylinderGeometry args={[0.34, 0.34, 0.05, 48]} />
          </mesh>
          {[-1, 1].flatMap((sx) => [-1, 0, 1].map((sy) => ({ sx, sy }))).map(({ sx, sy }) => (
            <mesh key={`${sx}${sy}`} position={[sx * (DOOR_W / 2 - 0.42), sy * (DOOR_H / 2 - 0.42), -DOOR_TOTAL / 2 - 0.03]} rotation={[Math.PI / 2, 0, 0]} material={bronze}>
              <cylinderGeometry args={[0.08, 0.08, 0.05, 24]} />
            </mesh>
          ))}

          {/* the logo itself as the face – with relief from the bump map */}
          <mesh position={[0, 0, DOOR_TOTAL / 2 + 0.002]}>
            <planeGeometry args={[DOOR_W, DOOR_H]} />
            <meshStandardMaterial
              ref={faceMatRef}
              emissive={new THREE.Color('#ff8a4a')}
              emissiveMap={logoTex}
              emissiveIntensity={0.05}
              map={logoTex}
              bumpMap={bumpTex}
              bumpScale={1.6}
              alphaTest={0.5}
              roughness={0.5}
              metalness={0.55}
              envMapIntensity={1.15}
            />
          </mesh>

          {/* soft cyan light leaking out of the keyhole on hover */}
          <pointLight ref={keyholeGlowRef} position={[-0.25, 0, 0.5]} color="#ffb27a" intensity={0} distance={3} />
        </group>

        {/* door-side knuckles: swing with the door, sit right behind the painted hinges */}
        {HINGES.map((h) => (
          <Knuckle key={h.top} yTop={h.top} yBottom={h.split + HINGE_GAP} material={hingeMat} ringMaterial={hingeDark} capTop />
        ))}
      </group>
    </group>
  );
};
