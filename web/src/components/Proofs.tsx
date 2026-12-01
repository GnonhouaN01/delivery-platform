import { Download, Eye } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, errorMessage } from '../api/client'
import { downloadBlob } from '../api/files'
import type { Proof } from '../api/types'
import { useAuth } from '../auth/AuthProvider'
import { formatTime } from './supervision'
import { Empty, ErrorState, Loading, useRemote } from './ui'
import { AsyncForm, FormError, PanelHeading } from './workflow'

type ImageProof = 'PHOTO' | 'SIGNATURE'
const proofLabels = { PHOTO: 'Photo', SIGNATURE: 'Signature', RECIPIENT_NAME: 'Nom du réceptionnaire' }

function imageType(type: Proof['type'], mime: string | null): mime is 'image/png' | 'image/jpeg' {
  return (type === 'SIGNATURE' || type === 'PHOTO') && (mime === 'image/png' || (type === 'PHOTO' && mime === 'image/jpeg'))
}

export function ProofPanel({ path }: { path: string }) {
  const { request } = useAuth()
  const load = useCallback((signal: AbortSignal) => request<Proof[]>(path + '/proofs', { signal }), [request, path])
  const { state, retry } = useRemote(load)
  return <section className="panel">
    <PanelHeading title="Preuves de livraison" />
    {state.pending ? <Loading /> : 'error' in state ? <ErrorState error={state.error} retry={retry} /> : state.data.length
      ? <ul className="resource-list proof-list">{state.data.map(proof => <ProofCard key={path + ':' + proof.id} path={path} proof={proof} />)}</ul>
      : <Empty>Aucune preuve de livraison.</Empty>}
  </section>
}

function ProofCard({ path, proof }: { path: string; proof: Proof }) {
  const { download, demo } = useAuth()
  const [preview, setPreview] = useState('')
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState<'preview' | 'download' | null>(null)
  const active = useRef<AbortController | null>(null)
  const objectUrl = useRef('')
  const title = proofLabels[proof.type]
  const isFile = proof.type !== 'RECIPIENT_NAME'
  const available = proof.has_file && isFile && !demo

  useEffect(() => () => {
    active.current?.abort()
    if (objectUrl.current) URL.revokeObjectURL(objectUrl.current)
  }, [])

  function closePreview() {
    if (objectUrl.current) URL.revokeObjectURL(objectUrl.current)
    objectUrl.current = ''
    setPreview('')
  }

  async function getFile(action: 'preview' | 'download') {
    if (!available || active.current) return
    const controller = new AbortController()
    active.current = controller
    setBusy(action)
    setFailure('')
    try {
      const response = await download(path + '/proofs/' + proof.id + '/file',
        imageType(proof.type, proof.content_type) ? proof.content_type : 'image/png, image/jpeg', controller.signal)
      const blob = await response.blob()
      if (controller.signal.aborted) return
      if (!blob.size || !imageType(proof.type, blob.type)) {
        setFailure('Le fichier de preuve est vide ou son format est indisponible.')
        return
      }
      if (action === 'download') {
        const extension = blob.type === 'image/png' ? 'png' : 'jpg'
        downloadBlob(blob, proof.type.toLowerCase() + '-' + proof.id + '.' + extension)
      } else {
        objectUrl.current = URL.createObjectURL(blob)
        setPreview(objectUrl.current)
      }
    } catch (error) {
      if (!controller.signal.aborted) setFailure(error instanceof ApiError && error.status === 404
        ? 'Ce fichier de preuve est indisponible.' : errorMessage(error))
    } finally {
      active.current = null
      if (!controller.signal.aborted) setBusy(null)
    }
  }

  return <li>
    <div>
      <strong>{title}</strong>
      {proof.recipient_name && <small>{proof.recipient_name}</small>}
      <small><time dateTime={proof.created_at}>{formatTime(proof.created_at)}</time> · Auteur nº {proof.created_by_id}</small>
      {isFile && proof.size_bytes !== null && <small>{new Intl.NumberFormat('fr-FR').format(proof.size_bytes)} octets</small>}
      {isFile && !available && <small>Fichier indisponible.</small>}
      {available && <div className="proof-actions">
        <button type="button" className="button secondary" disabled={!!busy} aria-expanded={!!preview}
          onClick={() => { if (preview) closePreview(); else void getFile('preview') }}>
          <Eye size={16} />{preview ? 'Masquer l’aperçu' : 'Afficher ' + (proof.type === 'PHOTO' ? 'la photo' : 'la signature')}
          <span className="sr-only"> (preuve {proof.id})</span>
        </button>
        <button type="button" className="button secondary" disabled={!!busy} onClick={() => void getFile('download')}>
          <Download size={16} /> Télécharger<span className="sr-only"> {title.toLowerCase()} (preuve {proof.id})</span>
        </button>
      </div>}
      {busy && <small role="status">Chargement du fichier…</small>}
      {failure && <p className="form-error proof-feedback" role="alert">{failure}</p>}
      {preview && <img className="proof-preview" src={preview} alt={title + ' de livraison'} onError={() => {
        closePreview()
        setFailure('Cet aperçu est indisponible.')
      }} />}
    </div>
  </li>
}

export function ProofUpload({ path, completed }: { path: string; completed: () => void }) {
  const { request } = useAuth()
  const [type, setType] = useState<ImageProof>('PHOTO')
  const input = useRef<HTMLInputElement>(null)
  return <section className="panel form-panel">
    <PanelHeading title="Photo ou signature" />
    <AsyncForm label="Ajouter le fichier" submit={async () => {
      const file = input.current?.files?.[0]
      if (!file?.size) throw new FormError('Choisissez un fichier image.')
      if (file.type && !imageType(type, file.type)) throw new FormError(type === 'PHOTO'
        ? 'Choisissez une image PNG ou JPEG.' : 'Choisissez une signature au format PNG.')
      const data = new FormData()
      data.set('type', type)
      data.set('file', file)
      try {
        await request<Proof>(path + '/proofs/upload', { method: 'POST', body: data })
      } catch (error) {
        if (error instanceof ApiError) {
          if (error.status === 409) throw new FormError('Vérifiez le statut de la mission et le nombre de preuves autorisé.')
          if (error.status === 413) throw new FormError('Le fichier ou ses dimensions dépassent la limite autorisée.')
          if (error.status === 415) throw new FormError('Le fichier ne contient pas une image du format attendu.')
        }
        throw error
      }
      completed()
    }}>
      <label>Type de fichier<select name="type" value={type} onChange={event => setType(event.target.value === 'SIGNATURE' ? 'SIGNATURE' : 'PHOTO')}>
        <option value="PHOTO">Photo</option><option value="SIGNATURE">Signature</option>
      </select></label>
      <label>Fichier de preuve<input ref={input} key={type} name="file" type="file" accept={type === 'PHOTO' ? 'image/png,image/jpeg' : 'image/png'} required /></label>
      <p className="field-note">{type === 'PHOTO' ? 'Image PNG ou JPEG.' : 'Image PNG d’une signature existante.'}</p>
    </AsyncForm>
  </section>
}
