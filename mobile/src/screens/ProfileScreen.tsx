import { Alert, ScrollView, Text } from 'react-native'
import { useSession } from '../session/SessionProvider'
import { Button, Card, styles } from '../ui/components'

export function ProfileScreen() {
  const { profile, logout } = useSession()
  return <ScrollView style={styles.screen} contentContainerStyle={styles.content}>
    <Card>
      <Text style={styles.heading} accessibilityRole="header">{profile?.nom}</Text>
      <Text style={styles.text}>{profile?.email}</Text>
      <Text style={styles.muted}>{profile?.role.libelle}</Text>
    </Card>
    <Button label="Se déconnecter" tone="secondary" onPress={() => Alert.alert('Déconnexion', 'Terminer la session dans cette application ?', [
      { text: 'Rester connecté', style: 'cancel' },
      { text: 'Se déconnecter', style: 'destructive', onPress: () => void logout() },
    ])} />
  </ScrollView>
}
