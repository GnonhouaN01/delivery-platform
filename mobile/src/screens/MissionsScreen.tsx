import { useFocusEffect } from '@react-navigation/native'
import type { NativeStackScreenProps } from '@react-navigation/native-stack'
import { useCallback, useRef, useState } from 'react'
import { FlatList, Pressable, RefreshControl, Text, View } from 'react-native'
import { errorMessage } from '../api/client'
import type { Mission, Page } from '../domain/types'
import type { DriverRoutes } from '../navigation/types'
import { useSession } from '../session/SessionProvider'
import { Button, Card, Feedback, Loading, Status, formatTime, styles } from '../ui/components'
import { colors } from '../ui/theme'

export function MissionsScreen({ navigation }: NativeStackScreenProps<DriverRoutes, 'Missions'>) {
  const { api, profile } = useSession()
  const [page, setPage] = useState<Page<Mission> | null>(null)
  const [items, setItems] = useState<Mission[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const request = useRef<AbortController | null>(null)

  const load = useCallback((offset: number) => {
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setLoading(true)
    setError('')
    void api.missions(offset, controller.signal).then(data => {
      if (controller.signal.aborted) return
      setPage(data)
      setItems(current => offset ? [...new Map([...current, ...data.items].map(mission => [mission.id, mission])).values()] : data.items)
    }).catch(cause => { if (!controller.signal.aborted) setError(errorMessage(cause)) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
  }, [api])

  useFocusEffect(useCallback(() => {
    load(0)
    return () => request.current?.abort()
  }, [load]))

  const hasMore = !!page?.items.length && page.offset + page.items.length < page.total
  return <FlatList style={styles.screen} contentContainerStyle={styles.content}
    data={items} keyExtractor={item => String(item.id)}
    refreshControl={<RefreshControl refreshing={loading && !!page} onRefresh={() => load(0)} tintColor={colors.blue} />}
    ListHeaderComponent={<View style={{ gap: 8 }}>
      <Text accessibilityRole="header" style={styles.title}>Mes missions</Text>
      {profile && <Text style={styles.muted}>{profile.nom}</Text>}
      <Feedback text={error} />
      {!!error && <Button label="Réessayer" tone="secondary" onPress={() => load(0)} />}
    </View>}
    ListEmptyComponent={loading ? <Loading /> : error ? null : <Card><Text style={styles.text}>Aucune mission attribuée.</Text></Card>}
    ListFooterComponent={hasMore ? <Button label="Afficher plus de missions" tone="secondary" disabled={loading}
      onPress={() => { if (page) load(page.offset + page.items.length) }} /> : null}
    renderItem={({ item }) => <Pressable accessibilityRole="button" accessibilityLabel={'Consulter ' + item.reference}
      onPress={() => navigation.navigate('Mission', { id: item.id })}>
      <Card>
        <View style={styles.row}><Text style={styles.heading}>{item.reference}</Text><Status status={item.status} /></View>
        <Text style={styles.label}>{item.customer.nom}</Text>
        <Text style={styles.text}>{item.destination_address.adresse}</Text>
        <Text style={styles.muted}>Prévue {formatTime(item.date_souhaitee)}</Text>
        {item.consignes && <Text style={styles.text}>{item.consignes}</Text>}
      </Card>
    </Pressable>}
  />
}
