import { Inter_400Regular } from '@expo-google-fonts/inter/400Regular'
import { Inter_700Bold } from '@expo-google-fonts/inter/700Bold'
import { DefaultTheme, NavigationContainer } from '@react-navigation/native'
import { createNativeStackNavigator } from '@react-navigation/native-stack'
import { useFonts } from 'expo-font'
import { StatusBar } from 'expo-status-bar'
import { useState } from 'react'
import { Text, View } from 'react-native'
import { SafeAreaProvider } from 'react-native-safe-area-context'
import { apiBase } from './api/config'
import type { DriverRoutes } from './navigation/types'
import { LoginScreen } from './screens/LoginScreen'
import { MissionScreen } from './screens/MissionScreen'
import { MissionsScreen } from './screens/MissionsScreen'
import { ProfileScreen } from './screens/ProfileScreen'
import { SessionProvider, useSession } from './session/SessionProvider'
import { Button, Feedback, Loading, styles } from './ui/components'
import { colors, fonts } from './ui/theme'

const Stack = createNativeStackNavigator<DriverRoutes>()
const theme = { ...DefaultTheme, colors: { ...DefaultTheme.colors, primary: colors.blue, background: colors.background, text: colors.text } }

function DriverNavigation() {
  const { profile, pending } = useSession()
  if (pending) return <View style={[styles.screen, { justifyContent: 'center' }]}><Loading message="Vérification de la session…" /></View>
  if (!profile) return <LoginScreen />
  return <NavigationContainer theme={theme}>
    <Stack.Navigator screenOptions={{ headerStyle: { backgroundColor: colors.nav }, headerTintColor: colors.white,
      headerTitleStyle: { fontFamily: fonts.bold }, contentStyle: { backgroundColor: colors.background } }}>
      <Stack.Screen name="Missions" component={MissionsScreen} options={({ navigation }) => ({
        title: 'Baby Delivery',
        headerRight: () => <Button label="Profil" tone="secondary" onPress={() => navigation.navigate('Profil')} />,
      })} />
      <Stack.Screen name="Mission" component={MissionScreen} options={{ title: 'Détail de la mission' }} />
      <Stack.Screen name="Profil" component={ProfileScreen} />
    </Stack.Navigator>
  </NavigationContainer>
}

export default function App() {
  const [loaded, fontError] = useFonts({ Inter_400Regular, Inter_700Bold })
  const [config] = useState(() => {
    try { return { base: apiBase(process.env.EXPO_PUBLIC_API_URL, __DEV__) } }
    catch (error) { return { message: (error as Error).message } }
  })

  return <SafeAreaProvider>
    <StatusBar style="dark" />
    {!loaded && !fontError ? <View style={[styles.screen, { justifyContent: 'center' }]}><Loading /></View>
      : config.base ? <SessionProvider base={config.base}><DriverNavigation /></SessionProvider>
        : <View style={[styles.screen, styles.content, { justifyContent: 'center' }]}>
          <Text style={styles.title}>Baby Delivery</Text><Feedback text={config.message} />
        </View>}
  </SafeAreaProvider>
}
