import type { ReactNode } from 'react'
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View, type TextInputProps } from 'react-native'
import { statusLabel } from '../domain/workflow'
import type { DeliveryStatus } from '../domain/types'
import { colors, fonts } from './theme'

export const formatTime = (value: string) => new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))

export function Button({ label, onPress, disabled, tone = 'primary' }: {
  label: string; onPress: () => void; disabled?: boolean; tone?: 'primary' | 'secondary' | 'danger'
}) {
  return <Pressable accessibilityRole="button" accessibilityState={{ disabled: !!disabled }} disabled={disabled}
    onPress={onPress} style={({ pressed }) => [styles.button, tone === 'secondary' && styles.secondary,
      tone === 'danger' && styles.danger, (pressed || disabled) && styles.dim]}>
    <Text style={[styles.buttonLabel, tone === 'secondary' && styles.secondaryLabel]}>{label}</Text>
  </Pressable>
}

export function Card({ children }: { children: ReactNode }) {
  return <View style={styles.card}>{children}</View>
}

export function Field({ label, ...props }: TextInputProps & { label: string }) {
  return <View style={styles.field}>
    <Text style={styles.label}>{label}</Text>
    <TextInput {...props} accessibilityLabel={label} placeholderTextColor={colors.muted}
      style={[styles.input, props.multiline && styles.multiline]} />
  </View>
}

export function Feedback({ text, kind = 'error' }: { text?: string | null; kind?: 'error' | 'success' }) {
  if (!text) return null
  return <Text accessibilityRole={kind === 'error' ? 'alert' : 'text'} accessibilityLiveRegion="polite"
    style={[styles.feedback, kind === 'success' && styles.success]}>{text}</Text>
}

export function Loading({ message = 'Chargement…' }: { message?: string }) {
  return <View style={styles.loading} accessibilityLiveRegion="polite">
    <ActivityIndicator color={colors.blue} /><Text style={styles.muted}>{message}</Text>
  </View>
}

const statusStyles: Record<DeliveryStatus, { color: string; backgroundColor: string }> = {
  EN_ATTENTE: { color: '#4B5371', backgroundColor: '#EDF0F6' },
  AFFECTEE: { color: '#2047BC', backgroundColor: '#E8EEFF' },
  EN_COURS: { color: '#6D4804', backgroundColor: '#FFF2D8' },
  LIVREE: { color: colors.success, backgroundColor: '#E1F5EA' },
  ECHEC: { color: colors.error, backgroundColor: '#FFEAF0' },
  ANNULEE: { color: '#4B5371', backgroundColor: '#EDF0F6' },
}

export function Status({ status }: { status: DeliveryStatus }) {
  return <Text style={[styles.badge, statusStyles[status]]}>{statusLabel[status]}</Text>
}

export const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  content: { paddingHorizontal: 20, paddingTop: 20, paddingBottom: 32, gap: 14 },
  title: { color: colors.text, fontFamily: fonts.bold, fontSize: 30 },
  heading: { color: colors.text, fontFamily: fonts.bold, fontSize: 19 },
  label: { color: colors.text, fontFamily: fonts.bold, fontSize: 14 },
  text: { fontFamily: fonts.regular, fontSize: 15, color: colors.text, lineHeight: 22 },
  muted: { color: colors.muted, fontFamily: fonts.regular, fontSize: 14, lineHeight: 20 },
  card: { backgroundColor: colors.white, borderRadius: 16, padding: 16, borderWidth: 1, borderColor: colors.line, gap: 10 },
  row: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 8, justifyContent: 'space-between' },
  button: { minHeight: 48, paddingHorizontal: 16, paddingVertical: 12, borderRadius: 10, backgroundColor: colors.blue,
    alignItems: 'center', justifyContent: 'center' },
  buttonLabel: { color: colors.white, fontFamily: fonts.bold, textAlign: 'center' },
  secondary: { backgroundColor: '#EDF2FF' },
  secondaryLabel: { color: '#2146AD' },
  danger: { backgroundColor: colors.error },
  dim: { opacity: .55 },
  field: { gap: 6 },
  input: { borderWidth: 1, borderColor: colors.line, borderRadius: 10, backgroundColor: colors.white, color: colors.text,
    fontFamily: fonts.regular, fontSize: 16, minHeight: 48, paddingHorizontal: 12, paddingVertical: 10 },
  multiline: { minHeight: 86, textAlignVertical: 'top' },
  feedback: { padding: 10, color: colors.error, backgroundColor: '#FFF0F3', borderRadius: 8, fontFamily: fonts.regular },
  success: { color: colors.success, backgroundColor: '#E8F6EE' },
  loading: { alignItems: 'center', justifyContent: 'center', padding: 20, gap: 8 },
  badge: { alignSelf: 'flex-start', borderRadius: 14, paddingHorizontal: 10, paddingVertical: 5, fontFamily: fonts.bold, fontSize: 12 },
})
