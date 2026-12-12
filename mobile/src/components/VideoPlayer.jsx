import { useVideoPlayer, VideoView } from 'expo-video';
import { useEffect, useRef } from 'react';

import { beginNativeActivity, endNativeActivity } from '../lib/nativeActivity';

/**
 * Video player with native controls that keeps the in-memory session alive
 * while the fullscreen player activity covers the app on Android/iOS.
 */
export default function VideoPlayer({ source, style, accessibilityLabel = 'Video evidence' }) {
  const player = useVideoPlayer(source);
  const inFullscreenRef = useRef(false);

  const handleFullscreenEnter = () => {
    if (inFullscreenRef.current) return;
    inFullscreenRef.current = true;
    beginNativeActivity();
  };

  const handleFullscreenExit = () => {
    if (!inFullscreenRef.current) return;
    inFullscreenRef.current = false;
    endNativeActivity();
  };

  useEffect(() => {
    return () => {
      if (inFullscreenRef.current) {
        inFullscreenRef.current = false;
        endNativeActivity();
      }
    };
  }, []);

  return (
    <VideoView
      style={style}
      player={player}
      nativeControls
      contentFit="contain"
      // textureView keeps the video clipped inside its rounded card while it
      // scrolls; the default Android surface can float above neighbouring cards.
      surfaceType="textureView"
      playsInline
      onFullscreenEnter={handleFullscreenEnter}
      onFullscreenExit={handleFullscreenExit}
      accessibilityLabel={accessibilityLabel}
    />
  );
}
