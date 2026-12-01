import { ArrowRight, Eye, EyeOff, LockKeyhole, Mail, Package, Route, Truck } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { useAuth } from '../auth/AuthProvider'
import { Brand } from '../components/ui'

export function LoginPage() {
  const auth = useAuth()
  const location = useLocation()
  const [busy, setBusy] = useState(false)
  const [visible, setVisible] = useState(false)
  const [error, setError] = useState('')
  const intended = (location.state as { from?: string } | null)?.from
  const redirect = intended?.startsWith('/') && !intended.startsWith('//') ? intended : '/tableau-de-bord'

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const form = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      await auth.login(String(form.get('email')).trim(), String(form.get('password')))
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  if (auth.user) return <Navigate to={auth.demo ? '/tableau-de-bord' :
    auth.user.role.code === 'DRIVER' && !intended ? '/missions' : redirect} replace />

  return <div className="login-shell">
    <section className="login-form-side">
      <Brand />
      <div className="login-form-block">
        <span className="login-lock"><LockKeyhole size={23} /></span>
        <h1>Connexion</h1>
        <p>Accédez à votre espace de gestion Baby Delivery.</p>
        <form onSubmit={submit}>
          {(error || auth.error) && <p role="alert" className="form-error">{error || auth.error}</p>}
          <label htmlFor="email">Adresse e-mail</label>
          <div className="input-with-icon"><Mail size={17} /><input id="email" name="email" type="email" autoComplete="username" placeholder="vous@exemple.fr" required /></div>
          <label htmlFor="password">Mot de passe</label>
          <div className="input-with-icon"><LockKeyhole size={17} /><input id="password" name="password" type={visible ? 'text' : 'password'} autoComplete="current-password" placeholder="Saisissez votre mot de passe" required />
            <button className="icon-button eye" type="button" onClick={() => setVisible(!visible)} aria-label={visible ? 'Masquer le mot de passe' : 'Afficher le mot de passe'}>{visible ? <EyeOff size={18} /> : <Eye size={18} />}</button>
          </div>
          <button className="button primary sign-in" type="submit" disabled={busy}>{busy ? 'Connexion en cours…' : 'Se connecter'}<ArrowRight size={17} /></button>
        </form>
        <button type="button" className="demo-link" disabled={busy} onClick={auth.startDemo}>Explorer la démonstration <ArrowRight size={15} /></button>
      </div>
    </section>
    <aside className="login-art">
      <div className="login-orbit orbit-one" /><div className="login-orbit orbit-two" /><div className="orbit-point one" /><div className="orbit-point two" />
      <div className="login-art-icons" aria-hidden="true"><span><Route size={29} /></span><strong><Truck size={62} strokeWidth={1.4} /></strong><span><Package size={29} /></span></div>
      <div className="login-art-copy"><h2>Pilotez vos livraisons.</h2><p>Suivez vos missions, vos équipes et votre flotte depuis un seul espace.</p></div>
    </aside>
  </div>
}
