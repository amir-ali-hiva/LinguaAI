/** Bilingual segmented TTS playback via Expo Speech (ADR-004). */

import * as Speech from 'expo-speech';
import type { SpeechSegment } from '@/types/api';

let cachedHasPersianVoice: boolean | null = null;
let playbackAborted = false;

export async function detectPersianVoiceSupport(): Promise<boolean> {
  if (cachedHasPersianVoice !== null) {
    return cachedHasPersianVoice;
  }
  try {
    const voices = await Speech.getAvailableVoicesAsync();
    cachedHasPersianVoice = voices.some((v) =>
      (v.language || '').toLowerCase().startsWith('fa')
    );
  } catch {
    cachedHasPersianVoice = false;
  }
  return cachedHasPersianVoice;
}

export function stopTutorSpeech(): void {
  playbackAborted = true;
  Speech.stop();
}

function speakSingle(text: string, language: string, rate: number): Promise<void> {
  return new Promise((resolve) => {
    Speech.speak(text, {
      language,
      rate,
      onDone: () => resolve(),
      onStopped: () => resolve(),
      onError: () => resolve(),
    });
  });
}

/**
 * Sequentially plays bilingual segments:
 * - English (`en`) always plays at requested rate (`0.75` or `1.0`).
 * - Persian (`fa`) plays only if an on-device `fa-IR` voice exists (otherwise text fallback).
 */
export async function playSpeechSegments(
  segments: SpeechSegment[],
  englishRate: 0.75 | 1.0 = 1.0
): Promise<void> {
  stopTutorSpeech();
  playbackAborted = false;
  const hasPersian = await detectPersianVoiceSupport();

  for (const seg of segments) {
    if (playbackAborted) {
      break;
    }
    const clean = seg.text.trim();
    if (!clean) {
      continue;
    }
    if (seg.lang === 'en') {
      await speakSingle(clean, 'en-US', englishRate);
    } else if (seg.lang === 'fa' && hasPersian) {
      await speakSingle(clean, 'fa-IR', 1.0);
    }
  }
}
