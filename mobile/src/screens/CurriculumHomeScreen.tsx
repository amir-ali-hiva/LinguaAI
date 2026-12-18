/** Screen 2: Curriculum Map, Mistake Memory Override & Offline Vocabulary Review (D-18, D-19, D-20). */

import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { apiClient } from '@/services/api';
import { offlineCache } from '@/services/offlineCache';
import { playSpeechSegments } from '@/services/speech';
import type { CurriculumOverview, LessonSummary, MistakeItem } from '@/types/api';

interface Props {
  onOpenClassroom: (lesson: LessonSummary, mode: 'teaching' | 'free_practice') => void;
  onOpenAssessment: (lessonCode: string, kind: 'cold-recall' | 'challenge' | 'unit', unitNum?: number) => void;
}

export function CurriculumHomeScreen({ onOpenClassroom, onOpenAssessment }: Props) {
  const [curriculum, setCurriculum] = useState<CurriculumOverview | null>(null);
  const [mistakes, setMistakes] = useState<MistakeItem[]>([]);
  const [offlineMode, setOfflineMode] = useState(false);
  const [expandedLessonCode, setExpandedLessonCode] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [curr, mist] = await Promise.all([apiClient.getCurriculum(), apiClient.listMistakes()]);
      setCurriculum(curr);
      setMistakes(mist);
      setOfflineMode(false);
      await Promise.all([offlineCache.saveCurriculum(curr), offlineCache.saveMistakes(mist)]);
    } catch {
      const [cachedCurr, cachedMist] = await Promise.all([
        offlineCache.loadCurriculum(),
        offlineCache.loadMistakes(),
      ]);
      setCurriculum(cachedCurr);
      setMistakes(cachedMist);
      setOfflineMode(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  async function handleMistakeOverride(id: number, status: 'resolved' | 'dismissed') {
    try {
      await apiClient.updateMistakeStatus(id, status);
      setMistakes((prev) => prev.filter((m) => m.id !== id));
    } catch {
      // ignore when offline
    }
  }

  if (loading || !curriculum) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color="#1E3A8A" />
      </View>
    );
  }

  return (
    <ScrollView contentContainerStyle={styles.page}>
      <View style={styles.headerRow}>
        <TouchableOpacity style={styles.refreshBtn} onPress={loadData}>
          <Text style={styles.refreshText}>به‌روزرسانی</Text>
        </TouchableOpacity>
        <View>
          <Text style={styles.title}>{curriculum.book_title}</Text>
          <Text style={styles.subtitle}>
            {offlineMode ? 'حالت آفلاین (مرور واژگان و نکات)' : `نقاط ضعف فعال: ${curriculum.active_mistakes_count} | مرور سررسید: ${curriculum.due_reviews_count}`}
          </Text>
        </View>
      </View>

      {mistakes.length > 0 ? (
        <View style={styles.sectionCard}>
          <Text style={styles.sectionTitle}>نقاط ضعف فعال (Mistake Memory)</Text>
          {mistakes.map((m) => (
            <View key={m.id} style={styles.mistakeRow}>
              <Text style={styles.mistakeFa}>{m.explanation_fa} (تکرار: {m.occurrence_count})</Text>
              <Text style={styles.mistakeEn}>{`${m.example_incorrect}  ->  ${m.example_correct}`}</Text>
              {!offlineMode ? (
                <View style={styles.btnRow}>
                  <TouchableOpacity style={styles.smallBtn} onPress={() => handleMistakeOverride(m.id, 'resolved')}>
                    <Text style={styles.smallBtnText}>یاد گرفتم</Text>
                  </TouchableOpacity>
                  <TouchableOpacity style={styles.smallBtnGhost} onPress={() => handleMistakeOverride(m.id, 'dismissed')}>
                    <Text style={styles.smallBtnGhostText}>خطای اشتباهی AI (حذف)</Text>
                  </TouchableOpacity>
                </View>
              ) : null}
            </View>
          ))}
        </View>
      ) : null}

      {curriculum.units.map((unit) => (
        <View key={unit.id} style={styles.sectionCard}>
          <View style={styles.unitHeader}>
            {!offlineMode ? (
              <TouchableOpacity
                style={styles.unitExamBtn}
                onPress={() => onOpenAssessment(`unit-${unit.unit_number}`, 'unit', unit.unit_number)}
              >
                <Text style={styles.unitExamText}>آزمون Unit {unit.unit_number}</Text>
              </TouchableOpacity>
            ) : null}
            <Text style={styles.sectionTitle}>{`Unit ${unit.unit_number}: ${unit.title}`}</Text>
          </View>

          {unit.lessons.map((lesson) => {
            const locked = lesson.status === 'locked';
            const expanded = expandedLessonCode === lesson.lesson_code;
            return (
              <View key={lesson.id} style={[styles.lessonCard, locked && styles.lessonLocked]}>
                <Text style={styles.lessonTitle}>{`${lesson.lesson_code} — ${lesson.title}`}</Text>
                <Text style={styles.lessonObj}>{`هدف: ${lesson.objective} | وضعیت: ${lesson.status}`}</Text>

                <View style={styles.btnRow}>
                  {!offlineMode && !locked ? (
                    <>
                      <TouchableOpacity style={styles.primarySmall} onPress={() => onOpenClassroom(lesson, 'teaching')}>
                        <Text style={styles.primarySmallText}>ورود به کلاس</Text>
                      </TouchableOpacity>
                      <TouchableOpacity
                        style={styles.smallBtn}
                        onPress={() => onOpenAssessment(lesson.lesson_code, 'cold-recall')}
                      >
                        <Text style={styles.smallBtnText}>چک تثبیت</Text>
                      </TouchableOpacity>
                    </>
                  ) : null}

                  {!offlineMode && locked ? (
                    <TouchableOpacity
                      style={styles.warnBtn}
                      onPress={() => onOpenAssessment(lesson.lesson_code, 'challenge')}
                    >
                      <Text style={styles.warnBtnText}>پرش با Challenge Check</Text>
                    </TouchableOpacity>
                  ) : null}

                  <TouchableOpacity
                    style={styles.smallBtnGhost}
                    onPress={() => setExpandedLessonCode(expanded ? null : lesson.lesson_code)}
                  >
                    <Text style={styles.smallBtnGhostText}>{expanded ? 'بستن واژگان' : 'مرور آفلاین واژگان'}</Text>
                  </TouchableOpacity>
                </View>

                {expanded && lesson.lesson_slice.vocabulary ? (
                  <View style={styles.vocabBox}>
                    {lesson.lesson_slice.vocabulary.map((v, idx) => (
                      <TouchableOpacity
                        key={idx}
                        style={styles.vocabRow}
                        onPress={() => playSpeechSegments([{ lang: 'en', text: v.en }], 0.75)}
                      >
                        <Text style={styles.vocabFa}>{v.fa}</Text>
                        <Text style={styles.vocabEn}>{v.en} 🔊</Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                ) : null}
              </View>
            );
          })}
        </View>
      ))}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  page: { padding: 16, gap: 14, backgroundColor: '#F8FAFC', maxWidth: 760, alignSelf: 'center', width: '100%' },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  title: { fontSize: 20, fontWeight: '700', color: '#0F172A', textAlign: 'right' },
  subtitle: { fontSize: 12, color: '#475569', textAlign: 'right', writingDirection: 'rtl', marginTop: 2 },
  refreshBtn: { backgroundColor: '#E2E8F0', paddingHorizontal: 12, paddingVertical: 8, borderRadius: 10 },
  refreshText: { fontSize: 12, fontWeight: '600', color: '#1E293B' },
  sectionCard: { backgroundColor: '#FFF', borderRadius: 14, padding: 14, gap: 10, borderWidth: 1, borderColor: '#E2E8F0' },
  unitHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  sectionTitle: { fontSize: 16, fontWeight: '700', color: '#1E3A8A', textAlign: 'right', writingDirection: 'rtl' },
  unitExamBtn: { backgroundColor: '#EDE9FE', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8 },
  unitExamText: { color: '#5B21B6', fontSize: 12, fontWeight: '700' },
  lessonCard: { borderWidth: 1, borderColor: '#CBD5E1', borderRadius: 12, padding: 12, gap: 8, backgroundColor: '#FFFFFF' },
  lessonLocked: { backgroundColor: '#F1F5F9', opacity: 0.85 },
  lessonTitle: { fontSize: 14, fontWeight: '700', color: '#0F172A', writingDirection: 'ltr', textAlign: 'left' },
  lessonObj: { fontSize: 12, color: '#475569', writingDirection: 'rtl', textAlign: 'right' },
  btnRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  primarySmall: { backgroundColor: '#1E3A8A', paddingHorizontal: 12, paddingVertical: 7, borderRadius: 8 },
  primarySmallText: { color: '#FFF', fontSize: 12, fontWeight: '700' },
  smallBtn: { backgroundColor: '#EFF6FF', paddingHorizontal: 10, paddingVertical: 7, borderRadius: 8 },
  smallBtnText: { color: '#1D4ED8', fontSize: 12, fontWeight: '600' },
  smallBtnGhost: { backgroundColor: '#F1F5F9', paddingHorizontal: 10, paddingVertical: 7, borderRadius: 8 },
  smallBtnGhostText: { color: '#475569', fontSize: 12 },
  warnBtn: { backgroundColor: '#FEF3C7', paddingHorizontal: 10, paddingVertical: 7, borderRadius: 8 },
  warnBtnText: { color: '#92400E', fontSize: 12, fontWeight: '600' },
  mistakeRow: { backgroundColor: '#FFFBEB', padding: 10, borderRadius: 10, gap: 6, borderWidth: 1, borderColor: '#FDE68A' },
  mistakeFa: { fontSize: 12, color: '#78350F', textAlign: 'right', writingDirection: 'rtl' },
  mistakeEn: { fontSize: 12, color: '#0F172A', textAlign: 'left', writingDirection: 'ltr', fontWeight: '600' },
  vocabBox: { marginTop: 6, paddingTop: 6, borderTopWidth: 1, borderTopColor: '#E2E8F0', gap: 6 },
  vocabRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 4 },
  vocabEn: { fontSize: 13, fontWeight: '600', color: '#1E3A8A', writingDirection: 'ltr' },
  vocabFa: { fontSize: 12, color: '#334155', writingDirection: 'rtl' },
});
