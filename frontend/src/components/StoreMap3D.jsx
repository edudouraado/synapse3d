// c:/github/synapse3d/frontend/src/components/StoreMap3D.jsx

import { useRef, useState, useEffect, useMemo, useCallback } from 'react'
import { Canvas } from '@react-three/fiber'
import { OrbitControls, Html, Line } from '@react-three/drei'
import * as THREE from 'three'
import FirstPersonViews from './FirstPersonViews'

const VFOV_DEG = 60
const DEFAULT_SOURCE = 'C:\\Users\\Gestor Estoque\\Videos\\Gravações de Tela\\Gravação de Tela 2026-03-10 092221.mp4'

function focalFromShape([H]) {
  return (0.5 * H) / Math.tan((VFOV_DEG * Math.PI) / 180 / 2)
}

function decodeBase64Bytes(b64) {
  const bin = atob(b64)
  const arr = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i)
  return arr
}

function buildPointCloud(depth, frameShape) {
  const gw = depth.width
  const gh = depth.height
  const [H, W] = frameShape
  const f = focalFromShape(frameShape)
  const xs = W / f
  const ys = H / f

  const rgb = depth.colors ? decodeBase64Bytes(depth.colors) : null
  const count = gw * gh
  const positions = new Float32Array(count * 3)
  const colors = new Float32Array(count * 3)

  let k = 0
  for (let gy = 0; gy < gh; gy++) {
    for (let gx = 0; gx < gw; gx++) {
      const idx = gy * gw + gx
      const d = depth.values[idx]
      const u = (gx + 0.5) / gw
      const v = (gy + 0.5) / gh

      positions[k] = (u - 0.5) * d * xs
      positions[k + 1] = -(v - 0.5) * d * ys
      positions[k + 2] = -d

      if (rgb) {
        const p = idx * 3
        colors[k] = rgb[p] / 255
        colors[k + 1] = rgb[p + 1] / 255
        colors[k + 2] = rgb[p + 2] / 255
      } else {
        const g = 1 - Math.min(d / 12, 1)
        colors[k] = 0.2
        colors[k + 1] = 0.5 + g * 0.4
        colors[k + 2] = 0.9
      }
      k += 3
    }
  }
  return { positions, colors, count }
}

function personFromDetection(detection, frameShape) {
  const [H, W] = frameShape
  const f = focalFromShape(frameShape)
  const [un, vn] = detection.normalized_center || [0.5, 0.5]
  const depth = detection.center_depth ?? 3.0

  const px = (un - 0.5) * depth * (W / f)
  const py = -(vn - 0.5) * depth * (H / f)
  const pz = -depth
  const eyeY = py + 0.55

  return {
    id: detection.id,
    confidence: detection.confidence,
    depth,
    position: [px, py, pz],
    eyePosition: [px, eyeY, pz],
    lookTarget: [px * 0.4, eyeY - 0.15, pz - 8],
    headRotation: detection.gaze?.head_rotation || [0, 0, 0],
    bbox: detection.bbox,
  }
}

const StoreMap3D = () => {
  const [people, setPeople] = useState([])
  const [pointCloud, setPointCloud] = useState(null)
  const [connected, setConnected] = useState(false)
  const [hasDepth, setHasDepth] = useState(false)
  const [error, setError] = useState('')
  const [source, setSource] = useState(DEFAULT_SOURCE)

  const wsRef = useRef(null)
  const manualCloseRef = useRef(false)

  const connect = useCallback((src) => {
    setError('')
    setPointCloud(null)
    setPeople([])
    setHasDepth(false)

    if (wsRef.current) {
      manualCloseRef.current = true
      try { wsRef.current.close() } catch (_) {}
    }

    const url = `ws://localhost:8000/ws/stream/cam_001?src=${encodeURIComponent(src)}`
    const ws = new WebSocket(url)
    wsRef.current = ws
    manualCloseRef.current = false

    ws.onopen = () => setConnected(true)

    ws.onmessage = (event) => {
      let message
      try { message = JSON.parse(event.data) } catch (_) { return }

      if (message.type === 'error') {
        setError(message.message || 'Erro na fonte')
        return
      }
      if (message.type !== 'detections') return

      const data = message.data
      const frameShape = data.frame_shape || [480, 640]

      if (data.depth) {
        setHasDepth(true)
        try {
          setPointCloud(buildPointCloud(data.depth, frameShape))
        } catch (e) {
          setError('Falha ao montar nuvem de pontos')
        }
      }

      const mapped = (data.detections || []).map((d, i) => {
        const p = personFromDetection({ ...d, id: i }, frameShape)
        p.gaze = d.gaze || null
        return p
      })
      setPeople(mapped)
    }

    ws.onclose = () => {
      setConnected(false)
      if (!manualCloseRef.current) {
        setTimeout(() => {
          if (!manualCloseRef.current && wsRef.current === ws) {
            connect(src)
          }
        }, 4000)
      }
    }

    ws.onerror = () => setError('Não foi possível conectar ao backend (porta 8000).')
  }, [])

  useEffect(() => {
    connect(source)
    return () => {
      manualCloseRef.current = true
      if (wsRef.current) wsRef.current.close()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div style={{ width: '100%', height: '100%', position: 'relative' }}>
      <Canvas shadows camera={{ position: [0, 1.6, 2.5], fov: 60 }} style={{ width: '100%', height: '100%' }}>
        <color attach="background" args={['#050510']} />
        <OrbitControls enablePan={true} minDistance={0.5} maxDistance={25} target={[0, 0, -4]} />

        <axesHelper args={[2]} />
        <gridHelper args={[20, 20, '#1e3a5f', '#0f1f33']} position={[0, -1.4, -5]} />

        {pointCloud && (
          <PointsCloud positions={pointCloud.positions} colors={pointCloud.colors} />
        )}

        {people.map((person) => (
          <PersonMarker key={person.id} person={person} />
        ))}

        <ambientLight intensity={0.8} />
        <directionalLight position={[5, 10, 5]} intensity={0.6} />
      </Canvas>

      <StatusPanel
        connected={connected}
        peopleCount={people.length}
        hasDepth={hasDepth}
        error={error}
        source={source}
        onChangeSource={setSource}
        onConnect={() => connect(source)}
      />

      <FirstPersonViews people={people} pointCloud={pointCloud} />
    </div>
  )
}

function PointsCloud({ positions, colors }) {
  const geometry = useMemo(() => {
    const g = new THREE.BufferGeometry()
    g.setAttribute('position', new THREE.BufferAttribute(positions, 3))
    g.setAttribute('color', new THREE.BufferAttribute(colors, 3))
    return g
  }, [positions, colors])

  useEffect(() => () => geometry.dispose(), [geometry])

  return (
    <points geometry={geometry} frustumCulled={false}>
      <pointsMaterial size={0.045} vertexColors sizeAttenuation toneMapped={false} />
    </points>
  )
}

function PersonMarker({ person }) {
  const [hovered, setHovered] = useState(false)
  const { eyePosition, lookTarget, position } = person
  const eye = new THREE.Vector3(...eyePosition)
  const dir = new THREE.Vector3(...lookTarget).sub(eye).normalize()
  const arrow = useMemo(
    () => new THREE.ArrowHelper(dir, new THREE.Vector3(0, 0, 0), 1.2, '#f39c12', 0.25, 0.15),
    [dir.x, dir.y, dir.z]
  )

  return (
    <group position={position}>
      <mesh onPointerOver={() => setHovered(true)} onPointerOut={() => setHovered(false)}>
        <capsuleGeometry args={[0.12, 0.45, 4, 8]} />
        <meshStandardMaterial
          color={hovered ? '#e74c3c' : '#3498db'}
          emissive={hovered ? '#e74c3c' : '#3498db'}
          emissiveIntensity={0.6}
        />
      </mesh>

      <mesh position={[0, 0.55, 0]}>
        <sphereGeometry args={[0.09, 16, 16]} />
        <meshStandardMaterial color="#2c3e50" emissive="#3498db" emissiveIntensity={0.3} />
      </mesh>

      <primitive object={arrow} position={[0, 0.55, 0]} />

      <Line
        points={[[0, 0.55, 0], [
          (lookTarget[0] - eyePosition[0]) * 0.15,
          0.55 + (lookTarget[1] - eyePosition[1]) * 0.15,
          (lookTarget[2] - eyePosition[2]) * 0.15,
        ]]}
        color="#f39c12"
        lineWidth={1}
        transparent
        opacity={0.4}
      />

      {hovered && (
        <Html position={[0, 0.9, 0]} center style={{ pointerEvents: 'none' }}>
          <div style={{
            background: 'rgba(0,0,0,0.85)', color: 'white', padding: '8px 10px',
            borderRadius: '8px', fontFamily: 'monospace', fontSize: '11px',
            minWidth: '140px', border: '1px solid #f39c12'
          }}>
            <div style={{ color: '#f39c12', fontWeight: 'bold', marginBottom: '4px' }}>
              Pessoa #{person.id}
            </div>
            <div>Distância: {person.depth.toFixed(1)} m</div>
            <div>Confiança: {(person.confidence * 100).toFixed(0)}%</div>
          </div>
        </Html>
      )}
    </group>
  )
}

function StatusPanel({ connected, peopleCount, hasDepth, error, source, onChangeSource, onConnect }) {
  return (
    <div style={{
      position: 'absolute', top: '6px', left: '6px', right: '6px',
      display: 'flex', flexDirection: 'column', gap: '4px', zIndex: 100
    }}>
      <div style={{
        display: 'flex', gap: '4px', alignItems: 'center',
        background: 'rgba(0,0,0,0.72)', padding: '4px 6px', borderRadius: '5px'
      }}>
        <input
          value={source}
          onChange={(e) => onChangeSource(e.target.value)}
          placeholder="Caminho de vídeo, RTSP ou 0"
          style={{
            flex: 1, minWidth: 0, background: '#0e1420', color: '#dfe6ee',
            border: '1px solid #33475f', borderRadius: '3px',
            padding: '3px 5px', fontSize: '9px', fontFamily: 'monospace'
          }}
        />
        <button
          onClick={onConnect}
          style={{
            background: '#0ea5e9', border: 'none', color: 'white',
            padding: '4px 8px', borderRadius: '3px', fontSize: '9px',
            fontWeight: 'bold', cursor: 'pointer'
          }}
        >
          Conectar
        </button>
      </div>

      <div style={{
        alignSelf: 'flex-start',
        background: connected ? 'rgba(46,204,113,0.92)' : 'rgba(231,76,60,0.92)',
        color: 'white', padding: '3px 7px', borderRadius: '4px',
        fontSize: '9px', fontFamily: 'monospace', lineHeight: 1.5
      }}>
        {connected ? '🟢 fonte conectada' : '🔴 desconectada'} · 👤 {peopleCount} · {hasDepth ? '🧊 3D ativo' : '⏳ 3D'}
      </div>

      {error && (
        <div style={{
          alignSelf: 'flex-start', maxWidth: '100%',
          background: 'rgba(231,76,60,0.95)', color: 'white',
          padding: '4px 7px', borderRadius: '4px', fontSize: '9px', fontFamily: 'monospace'
        }}>
          {error}
        </div>
      )}
    </div>
  )
}

export default StoreMap3D
