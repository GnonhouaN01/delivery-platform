import { useState } from 'react'
import { KeyboardAvoidingView, ScrollView, Text, View } from 'react-native'
import { SafeAreaView } from 'react-native-safe-area-context'
import { errorMessage } from '../api/client'
import { validateLogin } from '../domain/workflow'
import { useSession } from '../session/SessionProvider'
import { Button, Card, Feedback, Field, styles } from '../ui/components'
import { colors } from '../ui/theme'

export function LoginScreen() {
  const { login, notice } = useSession()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit() {
    if (busy) return
    const invalid = validateLogin(email, password)
    if (invalid) { setError(invalid); return }
    setBusy(true)
    setError('')
    try { await login(email, password) } catch (cause) {
      setError(errorMessage(cause))
      setPassword('')
    } finally { setBusy(false) }
  }

  return <SafeAreaView style={styles.screen}>
    <KeyboardAvoidingView style={styles.screen}>
      <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.content}>
        <View style={{ backgroundColor: colors.nav, borderRadius: 20, padding: 22, gap: 6, marginTop: 22 }}>
          <Text style={[styles.label, { color: '#C5D3FF' }]}>Baby Delivery</Text>
          <Text accessibilityRole="header" style={[styles.title, { color: colors.white }]}>Espace chauffeur</Text>
        </View>
        <Card>
          <Text accessibilityRole="header" style={styles.heading}>Connexion</Text>
          <Feedback text={error || notice} />
          <Field label="Adresse e-mail" value={email} onChangeText={setEmail} autoCapitalize="none"
            autoCorrect={false} keyboardType="email-address" autoComplete="username" editable={!busy} />
          <Field label="Mot de passe" value={password} onChangeText={setPassword} secureTextEntry
            autoCapitalize="none" autoComplete="current-password" editable={!busy} onSubmitEditing={() => void submit()} />
          <Button label={busy ? 'Connexion…' : 'Se connecter'} disabled={busy} onPress={() => void submit()} />
        </Card>
      </ScrollView>
    </KeyboardAvoidingView>
  </SafeAreaView>
}
