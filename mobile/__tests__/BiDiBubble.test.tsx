/** Mobile unit tests for BiDi component directional isolation (D-18, D-22). */

import React from 'react';
import { render } from '@testing-library/react-native';
import { BiDiBubble } from '../src/components/BiDiBubble';

describe('BiDiBubble', () => {
  it('renders separate RTL Persian and LTR English segments', () => {
    const { getByText } = render(
      <BiDiBubble
        role="tutor"
        transcriptText="آفرین! I'm from Iran."
        segments={[
          { lang: 'fa', text: 'آفرین!' },
          { lang: 'en', text: "I'm from Iran." },
        ]}
      />
    );

    const faNode = getByText('آفرین!');
    const enNode = getByText("I'm from Iran.");
    expect(faNode.props.style).toEqual(
      expect.arrayContaining([expect.objectContaining({ writingDirection: 'rtl' })])
    );
    expect(enNode.props.style).toEqual(
      expect.arrayContaining([expect.objectContaining({ writingDirection: 'ltr' })])
    );
  });
});
