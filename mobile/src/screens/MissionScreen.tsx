import { useFocusEffect, useIsFocused } from '@react-navigation/native'
import type { NativeStackScreenProps } from '@react-navigation/native-stack'
import { useCallback, useRef, useState } from 'react'
import { Alert, Keyboard, RefreshControl, ScrollView, Text, View } from 'react-native'
import { errorMessage } from '../api/client'
import type { Mission, Proof, ProofFile } from '../domain/types'
import { meetsProofRule, missionActions } from '../domain/workflow'
import { useMissionLocation } from '../gps/useMissionLocation'
import type { DriverRoutes } from '../navigation/types'
import { ProofEditor } from '../proofs/ProofEditor'
import { useSession } from '../session/SessionProvider'
import { Button, Card, Feedback, Field, Loading, Status, formatTime, styles } from '../ui/components'

const proofsLabels = { SIGNATURE: 'Signature', PHOTO: 'Photo', RECIPIENT_NAME: 'Réceptionnaire' }

export function MissionScreen({ route }: NativeStackScreenProps<DriverRoutes, 'Mission'>) {
  const { id } = route.params
  const { api } = useSession()
  const [mission, setMission] = useState<Mission | null>(null)
  const [proofs, setProofs] = useState<Proof[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [proofError, setProofError] = useState('')
  const [notice, setNotice] = useState('')
  const [recipient, setRecipient] = useState('')
  const [reason, setReason] = useState('')
  const [drawing, setDrawing] = useState(false)
  const working = useRef(false)
  const fetchController = useRef<AbortController | null>(null)
  const focused = useIsFocused()
  const scroll = useRef<ScrollView>(null)
  const active = mission?.status === 'EN_COURS'

  const load = useCallback(() => {
    if (working.current) return
    fetchController.current?.abort()
    const controller = new AbortController()
    fetchController.current = controller
    setLoading(true)
    setError('')
    setProofError('')
    void Promise.allSettled([api.mission(id, controller.signal), api.proofs(id, controller.signal)]).then(([detail, saved]) => {
      if (controller.signal.aborted) return
      if (detail.status === 'fulfilled') setMission(detail.value)
      else { setMission(null); setError(errorMessage(detail.reason)) }
      if (saved.status === 'fulfilled') setProofs(saved.value)
      else { setProofs([]); setProofError(errorMessage(saved.reason)) }
      setLoading(false)
    })
  }, [api, id])

  useFocusEffect(useCallback(() => {
    load()
    return () => fetchController.current?.abort()
  }, [load]))

  const gps = useMissionLocation(api, id, active && focused, load)

  async function perform(action: () => Promise<void>, message?: string) {
    if (working.current || loading) return false
    working.current = true
    setBusy(true)
    setError('')
    setNotice('')
    Keyboard.dismiss()
    try {
      await action()
      if (message) setNotice(message)
      return true
    } catch (cause) {
      setError(errorMessage(cause))
      return false
    } finally {
      working.current = false
      setBusy(false)
    }
  }

  function transition(action: 'start' | 'complete' | 'fail') {
    const motif = reason.trim()
    if (action === 'fail' && motif.length < 3) {
      setError('Saisissez un motif d’au moins trois caractères.')
      return
    }
    const run = () => void perform(async () => {
      if (action !== 'start') gps.stop()
      setMission(await api.transition(id, action, action === 'fail' ? motif : undefined))
    }, action === 'start' ? 'Mission démarrée.' : action === 'complete' ? 'Livraison confirmée.' : 'Échec enregistré.')
    if (action === 'start') run()
    else Alert.alert(action === 'complete' ? 'Confirmer la livraison' : 'Déclarer l’échec', 'Valider cette opération sur la mission ?', [
      { text: 'Annuler', style: 'cancel' }, { text: 'Confirmer', onPress: run },
    ])
  }

  function registerProof(proof: Proof) {
    setProofs(current => [...current.filter(item => item.id !== proof.id), proof])
  }

  const upload = (file: ProofFile) => perform(async () => {
    const result = await api.upload(id, file)
    if (result.status === 'confirmed') {
      registerProof(result.proof)
      setNotice('Fichier de preuve transmis.')
      return
    }
    setError('Envoi non confirmé. Vérifiez les preuves enregistrées avant tout nouvel envoi.')
    if (result.proofs) setProofs(result.proofs)
    else setProofError('Impossible de vérifier les preuves. Rechargez-les avant d’ajouter un fichier.')
  })

  return <ScrollView ref={scroll} style={styles.screen} contentContainerStyle={styles.content}
    keyboardShouldPersistTaps="handled" scrollEnabled={!drawing}
    refreshControl={<RefreshControl refreshing={loading && !!mission} onRefresh={load} enabled={!busy && !drawing} />}>
    {!mission && loading ? <Loading /> : <>
      <Feedback text={error} />
      <Feedback text={notice} kind="success" />
      {busy && <Loading message="Envoi en cours…" />}
      {!!error && <Button label="Actualiser la mission" tone="secondary" onPress={load} disabled={busy} />}
      {mission && <>
        <View style={styles.row}><Text accessibilityRole="header" style={styles.title}>{mission.reference}</Text><Status status={mission.status} /></View>
        <Card>
          <Text accessibilityRole="header" style={styles.heading}>Trajet et client</Text>
          <Text style={styles.text}>{mission.customer.nom} · {mission.customer.telephone}</Text>
          <Text style={styles.label}>Départ</Text><Text style={styles.text}>{mission.pickup_address.adresse}</Text>
          <Text style={styles.label}>Destination</Text><Text style={styles.text}>{mission.destination_address.adresse}</Text>
          <Text style={styles.muted}>{mission.vehicle.immatriculation} · {formatTime(mission.date_souhaitee)}</Text>
          {mission.consignes && <Text style={styles.text}>{mission.consignes}</Text>}
        </Card>
        {missionActions(mission.status).start && <Button label="Démarrer la mission" onPress={() => transition('start')} disabled={busy || loading} />}
        {active && <>
          <Card>
            <Text accessibilityRole="header" style={styles.heading}>Suivi GPS</Text>
            <Text style={styles.muted}>Le partage est limité à cette mission et à l’application au premier plan.</Text>
            <Feedback text={gps.error} />
            {gps.status && <Text style={styles.text} accessibilityLiveRegion="polite">{gps.status}</Text>}
            {gps.sentAt && <Text style={styles.muted}>Dernier envoi · {formatTime(gps.sentAt)}</Text>}
            <Button label={gps.enabled ? 'Arrêter le suivi' : gps.requesting ? 'Demande d’autorisation…' : 'Activer le GPS'}
              tone="secondary" disabled={gps.requesting || busy} onPress={() => { if (gps.enabled) gps.stop(); else void gps.enable() }} />
          </Card>
          <Card>
            <Text accessibilityRole="header" style={styles.heading}>Réception de la livraison</Text>
            <Field label="Nom du réceptionnaire" value={recipient} onChangeText={setRecipient} maxLength={150} editable={!busy} />
            <Button label="Enregistrer le réceptionnaire" disabled={busy || loading} onPress={() => {
              const name = recipient.trim()
              if (name.length < 2) { setError('Saisissez au moins deux caractères pour le nom.'); return }
              void perform(async () => { registerProof(await api.saveRecipient(id, name)); setRecipient('') }, 'Réceptionnaire enregistré.')
            }} />
          </Card>
          <ProofEditor submit={upload} setDrawing={setDrawing} disabled={busy || loading || !!proofError} />
        </>}
        <Card>
          <Text accessibilityRole="header" style={styles.heading}>Preuves enregistrées</Text>
          <Feedback text={proofError} />
          {!!proofError && <Button label="Recharger les preuves" tone="secondary" onPress={load} disabled={busy} />}
          {!proofError && !proofs.length && <Text style={styles.muted}>Aucune preuve sur cette mission.</Text>}
          {proofs.map(proof => <View key={proof.id} style={{ gap: 2 }}>
            <Text style={styles.text}>{proofsLabels[proof.type]}{proof.recipient_name ? ' · ' + proof.recipient_name : ''}</Text>
            <Text style={styles.muted}>{formatTime(proof.created_at)}</Text>
          </View>)}
        </Card>
        {active && <Card>
          <Text accessibilityRole="header" style={styles.heading}>Clôture de la mission</Text>
          {!meetsProofRule(proofs) && <Text style={styles.muted}>Ajoutez le nom du réceptionnaire ou une signature pour confirmer.</Text>}
          <Button label="Confirmer la livraison" disabled={busy || loading || !meetsProofRule(proofs)} onPress={() => transition('complete')} />
          <Field label="Motif de l’échec" value={reason} onChangeText={setReason} multiline maxLength={500} editable={!busy} />
          <Button label="Déclarer un échec" tone="danger" disabled={busy || loading} onPress={() => transition('fail')} />
        </Card>}
      </>}
    </>}
  </ScrollView>
}
