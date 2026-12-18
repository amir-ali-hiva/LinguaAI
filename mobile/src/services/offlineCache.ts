/** Read-only offline curriculum & review cache (D-20). */

import AsyncStorage from '@react-native-async-storage/async-storage';
import type { CurriculumOverview, MistakeItem } from '@/types/api';

const CURRICULUM_KEY = 'linguaai_offline_curriculum_v1';
const MISTAKES_KEY = 'linguaai_offline_mistakes_v1';

export const offlineCache = {
  async saveCurriculum(data: CurriculumOverview): Promise<void> {
    await AsyncStorage.setItem(CURRICULUM_KEY, JSON.stringify(data));
  },

  async loadCurriculum(): Promise<CurriculumOverview | null> {
    const raw = await AsyncStorage.getItem(CURRICULUM_KEY);
    return raw ? (JSON.parse(raw) as CurriculumOverview) : null;
  },

  async saveMistakes(items: MistakeItem[]): Promise<void> {
    await AsyncStorage.setItem(MISTAKES_KEY, JSON.stringify(items));
  },

  async loadMistakes(): Promise<MistakeItem[]> {
    const raw = await AsyncStorage.getItem(MISTAKES_KEY);
    return raw ? (JSON.parse(raw) as MistakeItem[]) : [];
  },
};
