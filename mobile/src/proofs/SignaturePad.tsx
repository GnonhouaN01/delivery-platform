import { useRef, useState } from 'react'
import { Text, View, type GestureResponderEvent } from 'react-native'
import Svg, { Polyline, Rect } from 'react-native-svg'
import { Button, Feedback, styles } from '../ui/components'
import { colors } from '../ui/theme'
import { saveSignature } from './files'
import type { ProofFile } from '../domain/types'

type Point = [number, number]
const height = 220

export function SignaturePad({ onPreview, disabled, setDrawing }: {
  onPreview: (file: ProofFile) => void; disabled: boolean; setDrawing: (drawing: boolean) => void
}) {
  const svg = useRef<Svg>(null)
  const width = useRef(1)
  const strokes = useRef<Point[][]>([])
  const [paths, setPaths] = useState<Point[][]>([])
  const [error, setError] = useState('')

  function point(event: GestureResponderEvent): Point {
    const { locationX, locationY } = event.nativeEvent
    return [Math.max(0, Math.min(1000, locationX / width.current * 1000)), Math.max(0, Math.min(height, locationY))]
  }

  function begin(event: GestureResponderEvent) {
    setDrawing(true)
    strokes.current.push([point(event)])
    setPaths(strokes.current.map(line => [...line]))
  }

  function extend(event: GestureResponderEvent) {
    const stroke = strokes.current.at(-1)
    if (!stroke || stroke.length >= 800) return
    stroke.push(point(event))
    setPaths(strokes.current.map(line => [...line]))
  }

  function clear() {
    strokes.current = []
    setPaths([])
    setError('')
  }

  function preview() {
    const canvas = svg.current
    if (!canvas) return
    setError('')
    try {
      canvas.toDataURL(data => {
        try {
          onPreview(saveSignature(data))
        } catch { setError('Impossible de préparer l’image de la signature.') }
      }, { width: Math.max(1, Math.round(width.current)), height })
    } catch { setError('Impossible de préparer l’image de la signature.') }
  }

  return <View style={{ gap: 8 }}>
    <Text style={styles.label}>Signature manuscrite</Text>
    <View accessibilityLabel="Zone de signature manuscrite" style={{ borderColor: colors.line, borderWidth: 1, borderRadius: 8, overflow: 'hidden', height }}
      onLayout={event => { width.current = Math.max(event.nativeEvent.layout.width - 2, 1) }}
      onStartShouldSetResponder={() => !disabled} onResponderGrant={begin} onResponderMove={extend}
      onResponderRelease={() => setDrawing(false)} onResponderTerminate={() => setDrawing(false)}
      onResponderTerminationRequest={() => false}>
      <View pointerEvents="none" style={{ flex: 1 }}>
        <Svg ref={svg} width="100%" height="100%" viewBox={`0 0 1000 ${height}`} preserveAspectRatio="none">
          <Rect width="1000" height={height} fill="#FFFFFF" />
          {paths.map((stroke, index) => <Polyline key={index} points={stroke.map(pair => pair.join(',')).join(' ')}
            stroke={colors.nav} opacity={1} fill="none" strokeWidth={5} strokeLinecap="round" strokeLinejoin="round" />)}
        </Svg>
      </View>
    </View>
    <Feedback text={error} />
    <Button label="Effacer la signature" tone="secondary" onPress={clear} disabled={disabled || !paths.length} />
    <Button label="Prévisualiser la signature" tone="secondary" onPress={preview} disabled={disabled || !paths.some(line => line.length > 1)} />
  </View>
}
