// c:/github/synapse3d/frontend/src/components/FirstPersonViews.jsx

import { useRef, useState, useEffect, useMemo } from 'react'
import * as THREE from 'three'

const FirstPersonViews = ({ people, pointCloud }) => {
  const [expandedId, setExpandedId] = useState(null)

  const expandedPerson = people.find(p => p.id === expandedId)

  return (
    <>
      <div style={{
        position: 'absolute',
        bottom: '8px',
        right: '8px',
        display: 'flex',
        flexDirection: 'column',
        gap: '8px',
        zIndex: 100,
        maxHeight: 'calc(100% - 16px)',
        overflowY: 'auto',
        width: '190px'
      }}>
        <div style={{
          color: 'white', fontSize: '10px', fontWeight: 'bold',
          fontFamily: 'monospace', textShadow: '0 0 4px black'
        }}>
          👁️ Primeira Pessoa ({people.length})
        </div>

        {!pointCloud && (
          <div style={{
            background: 'rgba(0,0,0,0.7)', color: '#bdc3c7',
            padding: '8px', borderRadius: '6px', fontSize: '9px', fontFamily: 'monospace'
          }}>
            Aguardando reconstrução 3D...
          </div>
        )}

        {pointCloud && people.length === 0 && (
          <div style={{
            background: 'rgba(0,0,0,0.7)', color: '#bdc3c7',
            padding: '8px', borderRadius: '6px', fontSize: '9px', fontFamily: 'monospace'
          }}>
            Nenhuma pessoa detectada
          </div>
        )}

        {pointCloud && people.map((person) => (
          <FirstPersonViewCard
            key={person.id}
            person={person}
            pointCloud={pointCloud}
            onExpand={() => setExpandedId(person.id)}
          />
        ))}
      </div>

      {expandedPerson && (
        <FirstPersonFullscreen
          person={expandedPerson}
          pointCloud={pointCloud}
          onClose={() => setExpandedId(null)}
        />
      )}
    </>
  )
}

function buildPointsObject(pointCloud) {
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.BufferAttribute(pointCloud.positions.slice(), 3))
  g.setAttribute('color', new THREE.BufferAttribute(pointCloud.colors.slice(), 3))
  const mat = new THREE.PointsMaterial({
    size: 0.045,
    vertexColors: true,
    sizeAttenuation: true,
    toneMapped: false
  })
  const points = new THREE.Points(g, mat)
  points.frustumCulled = false
  return { points, geometry: g, material: mat }
}

function disposePoints(obj) {
  if (!obj) return
  obj.points.parent && obj.points.parent.remove(obj.points)
  obj.geometry.dispose()
  obj.material.dispose()
}

function FirstPersonViewCard({ person, pointCloud, onExpand }) {
  const canvasRef = useRef(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas || !pointCloud) return

    const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false })
    renderer.setSize(180, 135, false)
    renderer.setPixelRatio(1)

    const scene = new THREE.Scene()
    scene.background = new THREE.Color('#050510')

    const built = buildPointsObject(pointCloud)
    scene.add(built.points)

    const camera = new THREE.PerspectiveCamera(80, 180 / 135, 0.05, 200)
    const eye = new THREE.Vector3(...person.eyePosition)
    const target = new THREE.Vector3(...person.lookTarget)
    camera.position.copy(eye)
    camera.lookAt(target)

    let raf
    let t = 0
    const animate = () => {
      raf = requestAnimationFrame(animate)
      t += 0.02
      const swayX = Math.sin(t) * 0.15
      const swayY = Math.cos(t * 0.7) * 0.08
      camera.lookAt(
        target.x + swayX,
        target.y + swayY,
        target.z
      )
      renderer.render(scene, camera)
    }
    animate()

    return () => {
      cancelAnimationFrame(raf)
      disposePoints(built)
      renderer.dispose()
    }
  }, [person, pointCloud])

  return (
    <div style={{
      background: 'rgba(0,0,0,0.85)',
      borderRadius: '8px',
      overflow: 'hidden',
      border: '1px solid #3498db',
      boxShadow: '0 4px 16px rgba(0,0,0,0.5)'
    }}>
      <div style={{
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        padding: '4px 7px', background: 'rgba(255,255,255,0.08)'
      }}>
        <span style={{ fontSize: '9px', fontWeight: 'bold', fontFamily: 'monospace', color: 'white' }}>
          👤 #{person.id} · {person.depth.toFixed(1)}m
        </span>
        <button
          onClick={onExpand}
          style={{
            background: 'rgba(243,156,18,0.25)', border: 'none', color: '#f39c12',
            padding: '2px 6px', borderRadius: '4px', fontSize: '9px', cursor: 'pointer'
          }}
        >
          🔍
        </button>
      </div>
      <canvas ref={canvasRef} style={{ display: 'block', width: '180px', height: '135px' }} />
    </div>
  )
}

function FirstPersonFullscreen({ person, pointCloud, onClose }) {
  const canvasRef = useRef(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas || !pointCloud) return

    const renderer = new THREE.WebGLRenderer({ canvas, antialias: true })
    renderer.setSize(window.innerWidth, window.innerHeight)
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))

    const scene = new THREE.Scene()
    scene.background = new THREE.Color('#050510')

    const built = buildPointsObject(pointCloud)
    scene.add(built.points)

    const camera = new THREE.PerspectiveCamera(90, window.innerWidth / window.innerHeight, 0.05, 200)
    const eye = new THREE.Vector3(...person.eyePosition)
    const target = new THREE.Vector3(...person.lookTarget)
    camera.position.copy(eye)
    camera.lookAt(target)

    let raf
    let t = 0
    const animate = () => {
      raf = requestAnimationFrame(animate)
      t += 0.015
      camera.lookAt(
        target.x + Math.sin(t) * 0.2,
        target.y + Math.cos(t * 0.7) * 0.1,
        target.z
      )
      renderer.render(scene, camera)
    }
    animate()

    const handleResize = () => {
      camera.aspect = window.innerWidth / window.innerHeight
      camera.updateProjectionMatrix()
      renderer.setSize(window.innerWidth, window.innerHeight)
    }
    const handleKey = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('resize', handleResize)
    window.addEventListener('keydown', handleKey)

    return () => {
      cancelAnimationFrame(raf)
      window.removeEventListener('resize', handleResize)
      window.removeEventListener('keydown', handleKey)
      disposePoints(built)
      renderer.dispose()
    }
  }, [person, pointCloud, onClose])

  return (
    <div style={{ position: 'fixed', inset: 0, background: '#050510', zIndex: 1000 }}>
      <canvas ref={canvasRef} style={{ display: 'block', width: '100vw', height: '100vh' }} />

      <div style={{
        position: 'absolute', top: '20px', left: '20px',
        background: 'rgba(0,0,0,0.75)', padding: '12px 20px',
        borderRadius: '8px', border: '1px solid #f39c12'
      }}>
        <div style={{ color: '#f39c12', fontSize: '14px', fontWeight: 'bold', fontFamily: 'monospace' }}>
          👁️ Primeira Pessoa - Pessoa #{person.id}
        </div>
        <div style={{ color: '#bdc3c7', fontSize: '11px', fontFamily: 'monospace', marginTop: '4px' }}>
          Reconstrução 3D da câmera · Distância {person.depth.toFixed(1)} m
        </div>
      </div>

      <button
        onClick={onClose}
        style={{
          position: 'absolute', top: '20px', right: '20px',
          background: 'rgba(231,76,60,0.9)', border: 'none', color: 'white',
          padding: '12px 20px', borderRadius: '8px', fontSize: '14px', cursor: 'pointer'
        }}
      >
        ✕ Fechar (ESC)
      </button>
    </div>
  )
}

export default FirstPersonViews
