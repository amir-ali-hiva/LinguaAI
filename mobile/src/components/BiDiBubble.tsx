/** BiDi-isolated message bubble preventing Persian RTL and English LTR collisions (D-18). */

import React from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import type { SpeechSegment } from '@/types/api';

interface BiDiBubbleProps {
  role: 'learner' | 'tutor';
  transcriptText: string;
  segments?: SpeechSegment[] | null;
  pronunciationNote?: string | null;
  onReplayEnglish?: (rate: 0.75 | 1.0) => void;
}

export function BiDiBubble({
  role,
  transcriptText,
  segments,
  pronunciationNote,
  onReplayEnglish,
}: BiDiBubbleProps) {
  const isTutor = role === 'tutor';
  const displaySegments: SpeechSegment[] =
    segments && segments.length > 0
      ? segments
      : [{ lang: /[a-zA-Z]/.test(transcriptText) && !/[\u0600-\u06FF]/.test(transcriptText) ? 'en' : 'fa', text: transcriptText }];

  return (
    <View style={[styles.container, isTutor ? styles.tutorBubble : styles.learnerBubble]}>
      {displaySegments.map((seg, idx) => {
        const isEn = seg.lang === 'en';
        return (
          <Text
            key={`${idx}-${seg.lang}`}
            style={[
              styles.textBase,
              isEn ? styles.ltrText : styles.rtlText,
              isTutor ? styles.tutorText : styles.learnerText,
            ]}
          >
            {seg.text}
          </Text>
        );
      })}

      {pronunciationNote ? (
        <Text style={[styles.noteText, styles.rtlText]}>{`نکته تلفظ: ${pronunciationNote}`}</Text>
      ) : null}

      {isTutor && onReplayEnglish && displaySegments.some((s) => s.lang === 'en') ? (
        <View style={styles.audioBar}>
          <TouchableOpacity style={styles.replayBtn} onPress={() => onReplayEnglish(1.0)}>
            <Text style={styles.replayLabel}>پخش انگلیسی 1.0x</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.replayBtn} onPress={() => onReplayEnglish(0.75)}>
            <Text style={styles.replayLabel}>آهسته 0.75x</Text>
          </TouchableOpacity>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    borderRadius: 14,
    padding: 12,
    marginVertical: 6,
    maxWidth: '88%',
    gap: 6,
  },
  tutorBubble: {
    alignSelf: 'flex-start',
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
  },
  learnerBubble: {
    alignSelf: 'flex-end',
    backgroundColor: '#1E3A8A',
  },
  textBase: {
    fontSize: 15,
    lineHeight: 22,
  },
  rtlText: {
    writingDirection: 'rtl',
    textAlign: 'right',
  },
  ltrText: {
    writingDirection: 'ltr',
    textAlign: 'left',
    fontWeight: '600',
  },
  tutorText: {
    color: '#0F172A',
  },
  learnerText: {
    color: '#FFFFFF',
  },
  noteText: {
    fontSize: 12,
    color: '#B45309',
    backgroundColor: '#FEF3C7',
    padding: 6,
    borderRadius: 8,
  },
  audioBar: {
    flexDirection: 'row',
    gap: 8,
    marginTop: 4,
  },
  replayBtn: {
    backgroundColor: '#EFF6FF',
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 8,
  },
  replayLabel: {
    color: '#1D4ED8',
    fontSize: 12,
    fontWeight: '600',
  },
});
