import React from 'react';
import { Text } from '@react-three/drei';
import labelFont from './fonts/NotoSans-Regular.ttf';

/**
 * Text in the 3D scene. It uses a font that ships with Loom: the default one is
 * downloaded, and the whole interface waits for it, forever when offline.
 */
export default function Label(props) {
  return <Text font={labelFont} {...props} />;
}
