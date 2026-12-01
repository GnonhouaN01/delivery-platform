import * as SecureStore from 'expo-secure-store'

const key = 'baby-delivery-driver-session-v1'

export function sessionVault(base: string) {
  const clear = () => SecureStore.deleteItemAsync(key)
  return {
    async read() {
      const saved = await SecureStore.getItemAsync(key)
      if (!saved) return null
      try {
        const data = JSON.parse(saved)
        if (data.base === base && typeof data.refresh === 'string') return data.refresh as string
      } catch { /* An unreadable entry cannot restore a session. */ }
      await clear()
      return null
    },
    write: (refresh: string) => SecureStore.setItemAsync(key, JSON.stringify({ base, refresh })),
    clear,
  }
}
