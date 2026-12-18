/** Screen 1: Lightweight Auth + Calibration Check for Units 1–2 (D-02, D-18, D-19). */

import React, { useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { apiClient, getApiBaseUrl, setApiBaseUrl, setAuthToken } from '@/services/api';
import type { Learner } from '@/types/api';

interface Props {
  onAuthenticated: (learner: Learner) => void;
}

export function OnboardingCalibrationScreen({ onAuthenticated }: Props) {
  const [step, setStep] = useState<'auth' | 'calibration'>('auth');
  const [isRegister, setIsRegister] = useState(true);
  const [serverUrl, setServerUrl] = useState(getApiBaseUrl());
  const [username, setUsername] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [password, setPassword] = useState('');
  const [learner, setLearner] = useState<Learner | null>(null);

  const [familiarity, setFamiliarity] = useState<'absolute_beginner' | 'knows_basics' | 'reviewed_unit1'>('absolute_beginner');
  const [q1, setQ1] = useState('');
  const [q2, setQ2] = useState('');
  const [q3, setQ3] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleAuth() {
    setError(null);
    setLoading(true);
    try {
      setApiBaseUrl(serverUrl);
      const res = isRegister
        ? await apiClient.register(username, displayName || username, password)
        : await apiClient.login(username, password);
      setAuthToken(res.access_token);
      setLearner(res.learner);
      if (res.learner.calibrated) {
        onAuthenticated(res.learner);
      } else {
        setStep('calibration');
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'خطا در اتصال به سرور');
    } finally {
      setLoading(false);
    }
  }

  async function handleCalibration() {
    if (!learner) return;
    setError(null);
    setLoading(true);
    try {
      await apiClient.submitCalibration(familiarity, [
        { question_id: 'c1', answer: q1 },
        { question_id: 'c2', answer: q2 },
        { question_id: 'c3', answer: q3 },
      ]);
      onAuthenticated({ ...learner, calibrated: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : 'خطا در ثبت جایابی');
    } finally {
      setLoading(false);
    }
  }

  if (step === 'calibration') {
    return (
      <ScrollView contentContainerStyle={styles.page}>
        <Text style={styles.title}>سنجش نقطه شروع (Evolve 1)</Text>
        <Text style={styles.subtitle}>
          این بررسی کوتاه فقط کمک می‌کند مشخص شود از کدام درس کتاب شروع کنیم و چقدر توضیح فارسی نیاز دارید.
        </Text>

        <View style={styles.card}>
          <Text style={styles.label}>آشنایی فعلی شما با انگلیسی:</Text>
          {[
            { key: 'absolute_beginner', label: 'مبتدی کامل (شروع از درس 1.1)' },
            { key: 'knows_basics', label: 'آشنا با جملات پایه (I am / What is)' },
            { key: 'reviewed_unit1', label: 'مباحث Unit 1 را بلدم (شروع از Unit 2)' },
          ].map((opt) => (
            <TouchableOpacity
              key={opt.key}
              style={[styles.choiceBtn, familiarity === opt.key && styles.choiceActive]}
              onPress={() => setFamiliarity(opt.key as typeof familiarity)}
            >
              <Text style={[styles.choiceText, familiarity === opt.key && styles.choiceTextActive]}>
                {opt.label}
              </Text>
            </TouchableOpacity>
          ))}

          <Text style={styles.label}>۱. جمله «من ایرانی هستم» را بنویسید (اختیاری):</Text>
          <TextInput style={styles.ltrInput} value={q1} onChangeText={setQ1} placeholder="e.g. I'm Iranian." />

          <Text style={styles.label}>۲. بپرسید «اسمت چیه؟» (اختیاری):</Text>
          <TextInput style={styles.ltrInput} value={q2} onChangeText={setQ2} placeholder="e.g. What's your name?" />

          <Text style={styles.label}>۳. بنویسید «او برادر من است» (اختیاری):</Text>
          <TextInput style={styles.ltrInput} value={q3} onChangeText={setQ3} placeholder="e.g. He's my brother." />

          {error ? <Text style={styles.error}>{error}</Text> : null}

          <TouchableOpacity style={styles.primaryBtn} onPress={handleCalibration} disabled={loading}>
            {loading ? <ActivityIndicator color="#FFF" /> : <Text style={styles.primaryBtnText}>ثبت و ورود به کلاس</Text>}
          </TouchableOpacity>
        </View>
      </ScrollView>
    );
  }

  return (
    <ScrollView contentContainerStyle={styles.page}>
      <Text style={styles.title}>LinguaAI — معلم خصوصی هوشمند</Text>
      <Text style={styles.subtitle}>آموزش ساختاریافته انگلیسی (سطح A1 - Evolve 1)</Text>

      <View style={styles.card}>
        <Text style={styles.label}>آدرس بک‌اند (برای تست گوشی آدرس IP شبکه محلی را بزنید):</Text>
        <TextInput style={styles.ltrInput} value={serverUrl} onChangeText={setServerUrl} autoCapitalize="none" />

        <Text style={styles.label}>نام کاربری:</Text>
        <TextInput style={styles.ltrInput} value={username} onChangeText={setUsername} autoCapitalize="none" placeholder="ali_learner" />

        {isRegister ? (
          <>
            <Text style={styles.label}>نام نمایشی:</Text>
            <TextInput style={styles.rtlInput} value={displayName} onChangeText={setDisplayName} placeholder="علی" />
          </>
        ) : null}

        <Text style={styles.label}>رمز عبور (حداقل ۶ کاراکتر):</Text>
        <TextInput style={styles.ltrInput} value={password} onChangeText={setPassword} secureTextEntry />

        {error ? <Text style={styles.error}>{error}</Text> : null}

        <TouchableOpacity style={styles.primaryBtn} onPress={handleAuth} disabled={loading}>
          {loading ? (
            <ActivityIndicator color="#FFF" />
          ) : (
            <Text style={styles.primaryBtnText}>{isRegister ? 'ساخت پروفایل و شروع' : 'ورود'}</Text>
          )}
        </TouchableOpacity>

        <TouchableOpacity onPress={() => setIsRegister((v) => !v)} style={styles.linkBtn}>
          <Text style={styles.linkText}>
            {isRegister ? 'قبلاً حساب ساخته‌اید؟ ورود' : 'کاربر جدید هستید؟ ساخت پروفایل'}
          </Text>
        </TouchableOpacity>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  page: {
    flexGrow: 1,
    padding: 20,
    backgroundColor: '#F8FAFC',
    justifyContent: 'center',
    maxWidth: 640,
    alignSelf: 'center',
    width: '100%',
  },
  title: { fontSize: 24, fontWeight: '700', color: '#0F172A', textAlign: 'right', writingDirection: 'rtl' },
  subtitle: { fontSize: 14, color: '#475569', textAlign: 'right', writingDirection: 'rtl', marginTop: 6, marginBottom: 16 },
  card: { backgroundColor: '#FFF', borderRadius: 16, padding: 16, gap: 10, borderWidth: 1, borderColor: '#E2E8F0' },
  label: { fontSize: 13, fontWeight: '600', color: '#334155', textAlign: 'right', writingDirection: 'rtl', marginTop: 6 },
  rtlInput: { borderWidth: 1, borderColor: '#CBD5E1', borderRadius: 10, padding: 10, textAlign: 'right', writingDirection: 'rtl', backgroundColor: '#F8FAFC' },
  ltrInput: { borderWidth: 1, borderColor: '#CBD5E1', borderRadius: 10, padding: 10, textAlign: 'left', writingDirection: 'ltr', backgroundColor: '#F8FAFC' },
  choiceBtn: { borderWidth: 1, borderColor: '#CBD5E1', borderRadius: 10, padding: 10 },
  choiceActive: { borderColor: '#1D4ED8', backgroundColor: '#EFF6FF' },
  choiceText: { textAlign: 'right', writingDirection: 'rtl', color: '#334155', fontSize: 13 },
  choiceTextActive: { color: '#1D4ED8', fontWeight: '700' },
  primaryBtn: { backgroundColor: '#1E3A8A', borderRadius: 12, paddingVertical: 13, alignItems: 'center', marginTop: 10 },
  primaryBtnText: { color: '#FFF', fontWeight: '700', fontSize: 15 },
  linkBtn: { paddingVertical: 8, alignItems: 'center' },
  linkText: { color: '#1D4ED8', fontSize: 13 },
  error: { color: '#B91C1C', fontSize: 12, textAlign: 'right' },
});
