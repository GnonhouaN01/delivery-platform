import * as ImagePicker from 'expo-image-picker'
import { useEffect, useRef, useState } from 'react'
import { Image, Text, View } from 'react-native'
import type { ProofFile } from '../domain/types'
import { acceptedImage } from '../domain/workflow'
import { Button, Card, Feedback, styles } from '../ui/components'
import { removeLocalProof } from './files'
import { SignaturePad } from './SignaturePad'

export function ProofEditor({ submit, disabled, setDrawing }: {
  submit: (file: ProofFile) => Promise<boolean>
  disabled: boolean
  setDrawing: (drawing: boolean) => void
}) {
  const [preview, setPreview] = useState<ProofFile | null>(null)
  const [signature, setSignature] = useState(false)
  const [taking, setTaking] = useState(false)
  const [error, setError] = useState('')
  const selected = useRef<ProofFile | null>(null)
  const mounted = useRef(true)
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      if (selected.current) removeLocalProof(selected.current.uri)
      selected.current = null
    }
  }, [])

  function choose(file: ProofFile | null) {
    if (selected.current && selected.current.uri !== file?.uri) removeLocalProof(selected.current.uri)
    if (!mounted.current) {
      if (file) removeLocalProof(file.uri)
      return
    }
    selected.current = file
    setPreview(file)
  }

  async function takePhoto() {
    setTaking(true)
    setError('')
    try {
      const permission = await ImagePicker.requestCameraPermissionsAsync()
      if (!permission.granted) {
        setError(permission.canAskAgain ? 'Autorisez l’appareil photo pour joindre une preuve.' : 'Autorisez l’appareil photo dans les paramètres Android.')
        return
      }
      const result = await ImagePicker.launchCameraAsync({ mediaTypes: ['images'], quality: .65, exif: false })
      const image = result.assets?.[0]
      if (result.canceled || !image) return
      const mime = image.mimeType || (/\.png$/i.test(image.uri) ? 'image/png' : /\.jpe?g$/i.test(image.uri) ? 'image/jpeg' : '')
      if (!acceptedImage('PHOTO', mime)) {
        removeLocalProof(image.uri)
        setError('L’appareil doit produire une photo PNG ou JPEG.')
        return
      }
      setSignature(false)
      choose({ type: 'PHOTO', uri: image.uri, mime: mime === 'image/png' ? 'image/png' : 'image/jpeg' })
    } catch {
      setError('La prise de photo a échoué. Vérifiez l’autorisation de la caméra.')
    } finally { setTaking(false) }
  }

  return <Card>
    <Text accessibilityRole="header" style={styles.heading}>Photo et signature</Text>
    <Feedback text={error} />
    {preview ? <>
      <Image source={{ uri: preview.uri }} accessible accessibilityLabel={preview.type === 'PHOTO' ? 'Aperçu de la photo' : 'Aperçu de la signature'}
        resizeMode="contain" style={{ width: '100%', height: 200, backgroundColor: '#EDF2FF', borderRadius: 8 }} />
      <Button label="Envoyer la preuve" disabled={disabled} onPress={() => {
        void submit(preview).then(ok => { if (ok) choose(null) })
      }} />
      <Button label="Annuler l’aperçu" tone="secondary" disabled={disabled} onPress={() => choose(null)} />
    </> : signature ? <>
      <SignaturePad disabled={disabled} setDrawing={setDrawing} onPreview={file => { setSignature(false); choose(file) }} />
      <Button label="Annuler la signature" tone="secondary" disabled={disabled} onPress={() => { setDrawing(false); setSignature(false) }} />
    </> : <View style={{ gap: 8 }}>
      <Button label={taking ? 'Ouverture de la caméra…' : 'Prendre une photo'} tone="secondary" disabled={disabled || taking} onPress={() => void takePhoto()} />
      <Button label="Tracer la signature" tone="secondary" disabled={disabled || taking} onPress={() => setSignature(true)} />
    </View>}
  </Card>
}
