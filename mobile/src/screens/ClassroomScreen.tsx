/** Screen 3: Bilingual AI Classroom with Push-to-Talk & Segmented TTS (D-16, D-17, D-18). */

import React, { useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { Audio } from 'expo-av';
import { BiDiBubble } from '@/components/BiDiBubble';
import { apiClient } from '@/services/api';
import { playSpeechSegments, stopTutorSpeech } from '@/services/speech';
import type { LessonSummary, SessionTurn } from '@/types/api';

interface Props {
  lesson: LessonSummary;
  mode: 'teaching' | 'free_practice';
  onBack: () => void;
  onStartColdRecall: (lessonCode: string) => void;
}

export function ClassroomScreen({ lesson, mode, onBack, onStartColdRecall }: Props) {
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [turns, setTurns] = useState<SessionTurn[]>([]);
  const [phase, setPhase] = useState<string>('teaching');
  const [stepIndex, setStepIndex] = useState<number>(0);
  const [readyForCheck, setReadyForCheck] = useState<boolean>(false);
  const [inputText, setInputText] = useState('');
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [recording, setRecording] = useState<Audio.Recording | null>(null);
  const [statusBanner, setStatusBanner] = useState<string | null>(null);

  const recStartRef = useRef<number>(0);
  const scrollRef = useRef<ScrollView>(null);

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        const s = await apiClient.createSession(lesson.lesson_code, mode);
        if (!mounted) return;
        setSessionId(s.id);
        setTurns(s.turns);
        setPhase(s.current_phase);
        setStepIndex(s.micro_step_index);
        const firstTutor = s.turns.find((t) => t.role === 'tutor');
        if (firstTutor?.speech_segments) {
          playSpeechSegments(firstTutor.speech_segments, 1.0);
        }
      } catch (e) {
        setStatusBanner(e instanceof Error ? e.message : 'خطا در شروع جلسه');
      } finally {
        if (mounted) setLoading(false);
      }
    })();

    return () => {
      mounted = false;
      stopTutorSpeech();
    };
  }, [lesson.lesson_code, mode]);

  async function handleSendText(requestedPersian = false) {
    if (!sessionId || sending) return;
    const text = requestedPersian && !inputText.trim() ? 'لطفاً به فارسی توضیح کوتاه بده.' : inputText.trim();
    if (!text) return;

    stopTutorSpeech();
    setSending(true);
    setStatusBanner(null);
    setInputText('');

    try {
      const res = await apiClient.sendTextTurn(sessionId, text, requestedPersian);
      applyTurnResult(res);
    } catch (e) {
      setStatusBanner(e instanceof Error ? e.message : 'خطا در ارسال پیام');
    } finally {
      setSending(false);
    }
  }

  async function startRecording() {
    if (!sessionId || sending || recording) return;
    stopTutorSpeech();
    setStatusBanner(null);
    try {
      const perm = await Audio.requestPermissionsAsync();
      if (!perm.granted) {
        setStatusBanner('دسترسی میکروفون داده نشد.');
        return;
      }
      await Audio.setAudioModeAsync({ allowsRecordingIOS: true, playsInSilentModeIOS: true });
      const { recording: rec } = await Audio.Recording.createAsync(Audio.RecordingOptionsPresets.HIGH_QUALITY);
      recStartRef.current = Date.now();
      setRecording(rec);
    } catch {
      setStatusBanner('ضبط صدا در این دستگاه در دسترس نیست؛ لطفاً تایپ کنید.');
    }
  }

  async function stopAndSendRecording() {
    if (!recording || !sessionId) return;
    const currentRec = recording;
    setRecording(null);
    const durationSeconds = (Date.now() - recStartRef.current) / 1000;

    try {
      await currentRec.stopAndUnloadAsync();
      const uri = currentRec.getURI();
      // Client-side duration pre-filter to save Free Tier quota (D-16)
      if (!uri || durationSeconds < 0.6) {
        setStatusBanner('صدا خیلی کوتاه بود (کمتر از ۰.۶ ثانیه)؛ دوباره نگه دارید و صحبت کنید.');
        return;
      }

      setSending(true);
      const res = await apiClient.sendAudioTurn(sessionId, uri, durationSeconds, 'audio/m4a');
      applyTurnResult(res);
    } catch (e) {
      setStatusBanner(e instanceof Error ? e.message : 'خطا در ارسال صوت');
    } finally {
      setSending(false);
    }
  }

  function applyTurnResult(res: Awaited<ReturnType<typeof apiClient.sendTextTurn>>) {
    const nowIso = new Date().toISOString();
    setTurns((prev) => [
      ...prev,
      {
        id: Date.now(),
        role: 'learner',
        input_mode: res.audio_quality === 'text' ? 'text' : 'audio',
        transcript_text: res.learner_transcript,
        created_at: nowIso,
      },
      {
        id: Date.now() + 1,
        role: 'tutor',
        input_mode: 'text',
        transcript_text: res.tutor_reply,
        speech_segments: res.speech_segments,
        turn_evidence: res.evidence,
        created_at: nowIso,
      },
    ]);
    setPhase(res.current_phase);
    setStepIndex(res.micro_step_index);
    setReadyForCheck(res.ready_for_cold_recall);
    if (res.escalated_mistake) {
      setStatusBanner('تمرین تقویتی (Micro-Drill) برای رفع خطای تکراری فعال شد.');
    }
    playSpeechSegments(res.speech_segments, 1.0);
    setTimeout(() => scrollRef.current?.scrollToEnd({ animated: true }), 100);
  }

  async function handleExit() {
    stopTutorSpeech();
    if (sessionId) {
      try {
        await apiClient.endSession(sessionId);
      } catch {
        // best effort summary
      }
    }
    onBack();
  }

  return (
    <View style={styles.container}>
      <View style={styles.topBar}>
        <TouchableOpacity style={styles.backBtn} onPress={handleExit}>
          <Text style={styles.backText}>پایان و خروج</Text>
        </TouchableOpacity>
        <View style={styles.headerMeta}>
          <Text style={styles.headerTitle}>{`${lesson.lesson_code}: ${lesson.title}`}</Text>
          <Text style={styles.phaseBadge}>{`فاز: ${phase} | گام ${stepIndex}/3`}</Text>
        </View>
      </View>

      {statusBanner ? <Text style={styles.banner}>{statusBanner}</Text> : null}

      {loading ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color="#1E3A8A" />
        </View>
      ) : (
        <ScrollView ref={scrollRef} contentContainerStyle={styles.chatList}>
          {turns.map((t) => (
            <BiDiBubble
              key={t.id}
              role={t.role}
              transcriptText={t.transcript_text}
              segments={t.speech_segments}
              pronunciationNote={t.turn_evidence?.pronunciation_note_fa}
              onReplayEnglish={(rate) => {
                if (t.speech_segments) playSpeechSegments(t.speech_segments, rate);
              }}
            />
          ))}
        </ScrollView>
      )}

      {readyForCheck ? (
        <TouchableOpacity style={styles.checkBanner} onPress={() => onStartColdRecall(lesson.lesson_code)}>
          <Text style={styles.checkBannerText}>آماده عبور هستید! شروع چک تثبیت بدون کمک (Cold-Recall Check)</Text>
        </TouchableOpacity>
      ) : null}

      <View style={styles.composer}>
        <View style={styles.quickActions}>
          <TouchableOpacity style={styles.helperBtn} onPress={() => handleSendText(true)} disabled={sending}>
            <Text style={styles.helperText}>توضیح به فارسی</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.helperBtn} onPress={stopTutorSpeech}>
            <Text style={styles.helperText}>توقف صدا</Text>
          </TouchableOpacity>
        </View>

        <View style={styles.inputRow}>
          <TextInput
            style={styles.textInput}
            value={inputText}
            onChangeText={setInputText}
            placeholder="Type English or Persian..."
            editable={!sending}
          />
          <TouchableOpacity style={styles.sendBtn} onPress={() => handleSendText(false)} disabled={sending}>
            <Text style={styles.sendText}>{sending ? '...' : 'ارسال'}</Text>
          </TouchableOpacity>
        </View>

        <TouchableOpacity
          style={[styles.pttBtn, recording && styles.pttRecording]}
          onPressIn={startRecording}
          onPressOut={stopAndSendRecording}
          disabled={sending}
        >
          <Text style={styles.pttText}>
            {recording ? 'در حال ضبط... رها کنید تا ارسال شود' : 'نگه دارید و صحبت کنید (Push-to-Talk)'}
          </Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#F8FAFC', maxWidth: 760, alignSelf: 'center', width: '100%' },
  topBar: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 12,
    backgroundColor: '#FFF',
    borderBottomWidth: 1,
    borderBottomColor: '#E2E8F0',
  },
  backBtn: { backgroundColor: '#F1F5F9', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8 },
  backText: { fontSize: 12, color: '#334155', fontWeight: '600' },
  headerMeta: { alignItems: 'flex-end' },
  headerTitle: { fontSize: 14, fontWeight: '700', color: '#0F172A' },
  phaseBadge: { fontSize: 11, color: '#1D4ED8', marginTop: 2 },
  banner: {
    backgroundColor: '#FEF3C7',
    color: '#92400E',
    padding: 8,
    textAlign: 'right',
    writingDirection: 'rtl',
    fontSize: 12,
  },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  chatList: { padding: 14, paddingBottom: 24 },
  checkBanner: { backgroundColor: '#15803D', padding: 12, marginHorizontal: 12, borderRadius: 10, alignItems: 'center' },
  checkBannerText: { color: '#FFF', fontWeight: '700', fontSize: 13, writingDirection: 'rtl' },
  composer: { padding: 12, backgroundColor: '#FFF', borderTopWidth: 1, borderTopColor: '#E2E8F0', gap: 8 },
  quickActions: { flexDirection: 'row', justifyContent: 'flex-end', gap: 8 },
  helperBtn: { backgroundColor: '#EFF6FF', paddingHorizontal: 10, paddingVertical: 5, borderRadius: 8 },
  helperText: { color: '#1D4ED8', fontSize: 12, fontWeight: '600' },
  inputRow: { flexDirection: 'row', gap: 8 },
  textInput: {
    flex: 1,
    borderWidth: 1,
    borderColor: '#CBD5E1',
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 8,
    backgroundColor: '#F8FAFC',
  },
  sendBtn: { backgroundColor: '#1E3A8A', paddingHorizontal: 16, justifyContent: 'center', borderRadius: 10 },
  sendText: { color: '#FFF', fontWeight: '700', fontSize: 13 },
  pttBtn: { backgroundColor: '#0F766E', borderRadius: 12, paddingVertical: 13, alignItems: 'center' },
  pttRecording: { backgroundColor: '#B91C1C' },
  pttText: { color: '#FFF', fontWeight: '700', fontSize: 14, writingDirection: 'rtl' },
});
