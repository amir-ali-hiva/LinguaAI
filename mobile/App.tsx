/** LinguaAI Expo App Root orchestrating the 4 MVP core screens (D-18). */

import React, { useState } from 'react';
import { SafeAreaView, StyleSheet } from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { AssessmentScreen } from '@/screens/AssessmentScreen';
import { ClassroomScreen } from '@/screens/ClassroomScreen';
import { CurriculumHomeScreen } from '@/screens/CurriculumHomeScreen';
import { OnboardingCalibrationScreen } from '@/screens/OnboardingCalibrationScreen';
import type { Learner, LessonSummary } from '@/types/api';

type Route =
  | { name: 'onboarding' }
  | { name: 'curriculum' }
  | { name: 'classroom'; lesson: LessonSummary; mode: 'teaching' | 'free_practice' }
  | { name: 'assessment'; lessonCode: string; kind: 'cold-recall' | 'challenge' | 'unit'; unitNumber?: number };

export default function App() {
  const [learner, setLearner] = useState<Learner | null>(null);
  const [route, setRoute] = useState<Route>({ name: 'onboarding' });

  return (
    <SafeAreaView style={styles.root}>
      <StatusBar style="dark" />
      {!learner || route.name === 'onboarding' ? (
        <OnboardingCalibrationScreen
          onAuthenticated={(authLearner) => {
            setLearner(authLearner);
            setRoute({ name: 'curriculum' });
          }}
        />
      ) : null}

      {learner && route.name === 'curriculum' ? (
        <CurriculumHomeScreen
          onOpenClassroom={(lesson, mode) => setRoute({ name: 'classroom', lesson, mode })}
          onOpenAssessment={(lessonCode, kind, unitNumber) =>
            setRoute({ name: 'assessment', lessonCode, kind, unitNumber })
          }
        />
      ) : null}

      {learner && route.name === 'classroom' ? (
        <ClassroomScreen
          lesson={route.lesson}
          mode={route.mode}
          onBack={() => setRoute({ name: 'curriculum' })}
          onStartColdRecall={(lessonCode) =>
            setRoute({ name: 'assessment', lessonCode, kind: 'cold-recall' })
          }
        />
      ) : null}

      {learner && route.name === 'assessment' ? (
        <AssessmentScreen
          lessonCode={route.lessonCode}
          kind={route.kind}
          unitNumber={route.unitNumber}
          onDone={() => setRoute({ name: 'curriculum' })}
        />
      ) : null}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: '#F8FAFC',
  },
});
