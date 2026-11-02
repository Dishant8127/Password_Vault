import React, { useState, useEffect, Suspense } from 'react';
import { Canvas, useThree } from '@react-three/fiber';
import { OrbitControls, Environment, Lightformer } from '@react-three/drei';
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
      <ambientLight intensity={0.55} color="#3a2e24" />
      <directionalLight position={[4, 5, 6]} intensity={1.5} color="#ffe3c4" />
      <pointLight position={[-5, 3, 3]} color="#ffb27a" intensity={1.2} distance={20} />
      <pointLight position={[5, -3, 3]} color="#ffd9b0" intensity={0.8} distance={18} />

      {/* Offline studio reflections so the copper reads as real metal */}
      <Environment resolution={touch ? 128 : 256}>
        <Lightformer form="rect" intensity={2.2} color="#ffe9d2" position={[0, 4, 5]} scale={[8, 3, 1]} />
        <Lightformer form="rect" intensity={1.1} color="#ffc99b" position={[-6, 0, 3]} rotation-y={Math.PI / 2} scale={[6, 4, 1]} />
        <Lightformer form="rect" intensity={0.8} color="#fff2e0" position={[6, -1, 3]} rotation-y={-Math.PI / 2} scale={[6, 4, 1]} />
        <Lightformer form="rect" intensity={0.5} color="#ffffff" position={[0, -4, 3]} rotation-x={Math.PI / 2} scale={[8, 3, 1]} />
      </Environment>

      <group onPointerEnter={() => setIsHovered(true)} onPointerLeave={() => setIsHovered(false)}>
        <VaultModel isOpen={isOpen} onToggle={onToggle} isHovered={isHovered} />
      </group>

      {/* On touch screens OrbitControls would trap the finger and block page scrolling, so it is desktop-only. */}
      {!touch && (
        <OrbitControls
          enableZoom={false}
          enablePan={false}
          minAzimuthAngle={-0.8}
          maxAzimuthAngle={0.8}
          minPolarAngle={Math.PI / 2.6}
          maxPolarAngle={Math.PI / 1.8}
        />
      )}
    </>
  );
}

export const VaultScene: React.FC<VaultSceneProps> = ({ isOpen, onToggle }) => {
  const [touch] = useState(() => typeof window !== 'undefined' && window.matchMedia('(pointer: coarse)').matches);

  return (
    <div className="h-full w-full cursor-pointer" style={{ touchAction: 'pan-y' }}>
      <Canvas
        camera={{ position: [0, 0.3, 6.4], fov: 42 }}
        gl={{ antialias: !touch, alpha: true, powerPreference: 'high-performance' }}
        dpr={touch ? [1, 1.25] : [1, 1.5]}
        style={{ touchAction: 'pan-y' }}
      >
        <Suspense fallback={null}>
          <SceneInner isOpen={isOpen} onToggle={onToggle} touch={touch} />
        </Suspense>
      </Canvas>
    </div>
  );
};
