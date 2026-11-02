import React, { useRef, useMemo } from 'react';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import { Text, Float, useTexture } from '@react-three/drei';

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
  const size = 512;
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
  for (let i = 0; i < 420; i++) {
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
  t.anisotropy = 8;
  return t;
}

function createGlowTexture(): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = c.height = 256;
  const g = c.getContext('2d')!;
  const gr = g.createRadialGradient(128, 128, 0, 128, 128, 180);
  gr.addColorStop(0, '#3a2416');
  gr.addColorStop(0.55, '#150d09');
  gr.addColorStop(1, '#070504');
  g.fillStyle = gr;
  g.fillRect(0, 0, 256, 256);
  return new THREE.CanvasTexture(c);
}

export const VaultModel: React.FC<VaultModelProps> = ({ isOpen, onToggle, isHovered }) => {
  const groupRef = useRef<THREE.Group>(null);
  const doorPivotRef = useRef<THREE.Group>(null);
  const coreGlowRef = useRef<THREE.PointLight>(null);
  const keyholeGlowRef = useRef<THREE.PointLight>(null);
  const coreSpinRef = useRef<THREE.Group>(null);

  const doorAngle = useRef(0);
  const openAmount = useRef(0);

  // Your logo, used as the real door face
  const [logoTex, bumpTex] = useTexture([`${BASE}vault_logo.png`, `${BASE}vault_bump.jpg`]) as THREE.Texture[];
  useMemo(() => {
    logoTex.colorSpace = THREE.SRGBColorSpace;
    logoTex.anisotropy = 8;
    logoTex.needsUpdate = true;
    bumpTex.anisotropy = 8;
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
      curveSegments: 20,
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
      curveSegments: 28,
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
      curveSegments: 28,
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
    () => new THREE.MeshStandardMaterial({ color: '#7a3f28', roughness: 0.42, metalness: 0.9 }),
    []
  );
  const copperBody = useMemo(
    () => new THREE.MeshStandardMaterial({ color: '#a05a3b', roughness: 0.38, metalness: 0.92 }),
    []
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
    const targetDoor = isOpen ? 1.35 : 0;
    doorAngle.current = THREE.MathUtils.damp(doorAngle.current, targetDoor, 3.5, delta);
    openAmount.current = doorAngle.current / 1.35;
    if (doorPivotRef.current) doorPivotRef.current.rotation.y = doorAngle.current;

    // whole vault: gentle sway + mouse tilt + turn slightly when open so the door swings clear
    if (groupRef.current) {
      const sway = Math.sin(t * 0.6) * 0.12;
      const targetY = (state.pointer.x * Math.PI) / 9 + sway + openAmount.current * 0.5;
      const targetX = (-state.pointer.y * Math.PI) / 14;
      groupRef.current.rotation.y = THREE.MathUtils.lerp(groupRef.current.rotation.y, targetY, 0.06);
      groupRef.current.rotation.x = THREE.MathUtils.lerp(groupRef.current.rotation.x, targetX, 0.06);
      groupRef.current.position.y = Math.sin(t * 0.9) * 0.05;
      groupRef.current.position.x = THREE.MathUtils.lerp(groupRef.current.position.x, isOpen ? -0.45 : 0, 0.06);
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

          {/* the logo itself as the face – with relief from the bump map */}
          <mesh position={[0, 0, DOOR_TOTAL / 2 + 0.002]}>
            <planeGeometry args={[DOOR_W, DOOR_H]} />
            <meshStandardMaterial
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

        {/* real hinge barrels at the same places as the logo's hinges */}
        {[DOOR_H * 0.26, -DOOR_H * 0.26].map((y) => (
          <mesh key={y} position={[0.02, y, 0.02]} material={bronze}>
            <cylinderGeometry args={[0.1, 0.1, 0.5, 24]} />
          </mesh>
        ))}
      </group>
    </group>
  );
};
