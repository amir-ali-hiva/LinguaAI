/** Screen 4: Unassisted Cold-Recall Check, Challenge Check & Unit Assessment (D-07, D-08, D-18). */

import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { apiClient } from '@/services/api';
import type { AssessmentResult, AssessmentStart } from '@/types/api';

interface Props {
  lessonCode: string;
  kind: 'cold-recall' | 'challenge' | 'unit';
  unitNumber?: number;
  onDone: () => void;
}

export function AssessmentScreen({ lessonCode, kind, unitNumber, onDone }: Props) {
  const [quiz, setQuiz] = useState<AssessmentStart | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<AssessmentResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const data =
          kind === 'unit' && unitNumber
            ? await apiClient.getUnitAssessment(unitNumber)
            : await apiClient.getAssessment(lessonCode, kind === 'challenge' ? 'challenge' : 'cold-recall');
        setQuiz(data);
      } finally {
        setLoading(false);
      }
    })();
  }, [lessonCode, kind, unitNumber]);

  async function handleSubmit() {
    if (!quiz) return;
    setSubmitting(true);
    try {
      const payload = quiz.items.map((it) => ({ item_id: it.id, answer: answers[it.id] || '' }));
      const res =
        kind === 'unit' && unitNumber
          ? await apiClient.submitUnitAssessment(unitNumber, payload)
          : await apiClient.submitAssessment(lessonCode, kind === 'challenge' ? 'challenge' : 'cold-recall', payload);
      setResult(res);
    } finally {
      setSubmitting(false);
    }
  }

  if (loading || !quiz) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color="#1E3A8A" />
      </View>
    );
  }

  return (
    <ScrollView contentContainerStyle={styles.page}>
      <TouchableOpacity style={styles.backBtn} onPress={onDone}>
        <Text style={styles.backText}>بازگشت به نقشه درس‌ها</Text>
      </TouchableOpacity>

      <Text style={styles.title}>{quiz.lesson_title}</Text>
      <Text style={styles.subtitle}>پاسخ‌ها را بدون کمک بنویسید (حداقل امتیاز قبولی ۷۵٪ برای Mastery Gate):</Text>

      {quiz.items.map((item, idx) => (
        <View key={item.id} style={styles.card}>
          <Text style={styles.prompt}>{`${idx + 1}. ${item.prompt_fa}`}</Text>
          <TextInput
            style={styles.input}
            value={answers[item.id] || ''}
            onChangeText={(txt) => setAnswers((prev) => ({ ...prev, [item.id]: txt }))}
            placeholder="Write your answer in English..."
            editable={!result}
          />
        </View>
      ))}

      {!result ? (
        <TouchableOpacity style={styles.primaryBtn} onPress={handleSubmit} disabled={submitting}>
          <Text style={styles.primaryText}>{submitting ? 'در حال بررسی...' : 'ثبت و بررسی نتیجه'}</Text>
        </TouchableOpacity>
      ) : (
        <View style={[styles.resultCard, result.passed ? styles.passBox : styles.failBox]}>
          <Text style={styles.resultTitle}>{result.feedback_summary_fa}</Text>
          {result.unlocked_next_lesson_code ? (
            <Text style={styles.unlockText}>{`درس ${result.unlocked_next_lesson_code} باز شد!`}</Text>
          ) : null}
          {result.item_results.map((r) => (
            <View key={r.item_id} style={styles.fbRow}>
              <Text style={styles.fbStatus}>{r.is_correct ? '✅ درست' : '❌ نیاز به مرور'}</Text>
              <Text style={styles.fbText}>{r.feedback_fa}</Text>
            </View>
          ))}
          <TouchableOpacity style={styles.primaryBtn} onPress={onDone}>
            <Text style={styles.primaryText}>ادامه</Text>
          </TouchableOpacity>
        </View>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  page: { padding: 16, gap: 12, backgroundColor: '#F8FAFC', maxWidth: 700, alignSelf: 'center', width: '100%' },
  backBtn: { alignSelf: 'flex-start', backgroundColor: '#E2E8F0', paddingHorizontal: 12, paddingVertical: 7, borderRadius: 8 },
  backText: { fontSize: 12, color: '#1E293B', fontWeight: '600' },
  title: { fontSize: 20, fontWeight: '700', color: '#0F172A', textAlign: 'right' },
  subtitle: { fontSize: 13, color: '#475569', textAlign: 'right', writingDirection: 'rtl' },
  card: { backgroundColor: '#FFF', borderRadius: 12, padding: 12, gap: 8, borderWidth: 1, borderColor: '#E2E8F0' },
  prompt: { fontSize: 14, fontWeight: '600', color: '#0F172A', textAlign: 'right', writingDirection: 'rtl' },
  input: { borderWidth: 1, borderColor: '#CBD5E1', borderRadius: 10, padding: 10, textAlign: 'left', writingDirection: 'ltr', backgroundColor: '#F8FAFC' },
  primaryBtn: { backgroundColor: '#1E3A8A', borderRadius: 12, paddingVertical: 13, alignItems: 'center', marginTop: 6 },
  primaryText: { color: '#FFF', fontWeight: '700', fontSize: 15 },
  resultCard: { borderRadius: 14, padding: 14, gap: 8, borderWidth: 1 },
  passBox: { backgroundColor: '#DCFCE7', borderColor: '#16A34A' },
  failBox: { backgroundColor: '#FEE2E2', borderColor: '#DC2626' },
  resultTitle: { fontSize: 15, fontWeight: '700', textAlign: 'right', writingDirection: 'rtl', color: '#0F172A' },
  unlockText: { fontSize: 13, fontWeight: '700', color: '#15803D', textAlign: 'right' },
  fbRow: { backgroundColor: '#FFF', padding: 8, borderRadius: 8, gap: 4 },
  fbStatus: { fontSize: 12, fontWeight: '700', textAlign: 'right' },
  fbText: { fontSize: 12, color: '#334155', textAlign: 'right', writingDirection: 'rtl' },
});
