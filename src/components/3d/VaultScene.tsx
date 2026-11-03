import React, { useState, useEffect, useRef, Suspense } from 'react';
import { Canvas, useThree } from '@react-three/fiber';
import { OrbitControls, Environment, Lightformer, ContactShadows } from '@react-three/drei';
import * as THREE from 'three';
import { VaultModel } from './VaultModel';

interface VaultSceneProps {
  isOpen: boolean;
  onToggle: () => void;
}

/** Pulls the camera back on narrow canvases so the whole vault (and its open door) stays in frame. */
function CameraFit() {
  const size = useThree((s) => s.size);
  const camera = useThree((s) => s.camera);
  useEffect(() => {
    const aspect = size.width / size.height;
    camera.position.z = aspect < 0.85 ? 8.6 : size.width < 480 ? 7.6 : size.width < 700 ? 7 : 6.4;
    camera.updateProjectionMatrix();
  }, [size.width, size.height, camera]);
  return null;
}

function SceneInner({ isOpen, onToggle, touch }: VaultSceneProps & { touch: boolean }) {
  const [isHovered, setIsHovered] = useState(false);

  return (
    <>
      <CameraFit />
      <ambientLight intensity={0.8} color="#4a3a2d" />
      {/* key light (front-right, top) */}
      <directionalLight position={[4, 5, 6]} intensity={2.3} color="#ffe3c4" />
      {/* warm fill from the left */}
      <directionalLight position={[-6, 1.5, 4]} intensity={1.2} color="#ffb27a" />
      {/* single rim light */}
      <directionalLight position={[-3, 3, -5]} intensity={1.6} color="#ffc99b" />

      {/* Offline studio reflections – optimized */}
      <Environment resolution={64}>
        <Lightformer form="rect" intensity={2.2} color="#ffe9d2" position={[0, 4, 5]} scale={[8, 3, 1]} />
        <Lightformer form="rect" intensity={1.1} color="#ffc99b" position={[-6, 0, 3]} rotation-y={Math.PI / 2} scale={[6, 4, 1]} />
      </Environment>

      {/* frames={1} prevents ContactShadows from calculating every single frame */}
      <ContactShadows position={[0, -1.78, -0.4]} opacity={0.4} scale={9} blur={2} far={3} frames={1} color="#000000" />

      <group onPointerEnter={() => setIsHovered(true)} onPointerLeave={() => setIsHovered(false)}>
        <VaultModel isOpen={isOpen} onToggle={onToggle} isHovered={isHovered} />
      </group>

      {!touch && (
        <OrbitControls
          enableZoom={false}
          enablePan={false}
          minAzimuthAngle={-0.5}
          maxAzimuthAngle={0.5}
          minPolarAngle={Math.PI / 2.6}
          maxPolarAngle={Math.PI / 1.8}
        />
      )}
    </>
  );
}

export const VaultScene: React.FC<VaultSceneProps> = ({ isOpen, onToggle }) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const [isVisible, setIsVisible] = useState(true);
  const [touch] = useState(() => typeof window !== 'undefined' && window.matchMedia('(pointer: coarse)').matches);

  useEffect(() => {
    if (!containerRef.current) return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        setIsVisible(entry.isIntersecting);
      },
      { threshold: 0.05 }
    );
    observer.observe(containerRef.current);
    return () => observer.disconnect();
  }, []);

  return (
    <div ref={containerRef} className="h-full w-full cursor-pointer" style={{ touchAction: 'pan-y' }}>
      <Canvas
        frameloop={isVisible ? 'always' : 'never'}
        performance={{ min: 0.5 }}
        camera={{ position: [0, 0.3, 6.4], fov: 42 }}
        gl={{
          antialias: !touch,
          alpha: true,
          powerPreference: 'high-performance',
          toneMapping: THREE.ACESFilmicToneMapping,
          toneMappingExposure: 1.15
        }}
        dpr={[1, 1.25]}
        style={{ touchAction: 'pan-y', pointerEvents: isVisible ? 'auto' : 'none' }}
      >
        <Suspense fallback={null}>
          <SceneInner isOpen={isOpen} onToggle={onToggle} touch={touch} />
        </Suspense>
      </Canvas>
    </div>
  );
};
