import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import {
  RecordingPresets,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
  useAudioPlayer,
  useAudioPlayerStatus,
  useAudioRecorder,
} from 'expo-audio';
import { useEffect, useState } from 'react';
import { ActivityIndicator, Platform, Pressable, StyleSheet, Text, View } from 'react-native';

import { MAX_EVIDENCE_BYTES, MAX_EVIDENCE_MB } from '../lib/evidence';
import { beginNativeActivity, endNativeActivity } from '../lib/nativeActivity';
import { colors, fonts, radii, spacing } from '../theme/tokens';

const MAX_SECONDS = 300; // 5 minutes, well inside the backend size limit

// The formats the backend accepts for audio evidence. The picker offers these
// plus a general audio filter, because some phones label a file only as
// "audio"; the extension is still checked before the file is attached.
const AUDIO_EXTENSIONS = ['.mp3', '.m4a', '.wav', '.aac', '.ogg'];
const AUDIO_PICKER_TYPES = [
  'audio/mpeg',
  'audio/mp4',
  'audio/x-m4a',
  'audio/wav',
  'audio/x-wav',
  'audio/aac',
  'audio/ogg',
  'audio/*',
];

function clock(seconds) {
  const total = Math.max(0, Math.round(seconds));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
}

function extensionOf(name = '') {
  const match = /\.[a-z0-9]{2,5}$/i.exec(name);
  return match ? match[0].toLowerCase() : '';
}

/** Playback and delete controls for audio that is already attached. */
function AudioPreview({ uri, fileName, onRemove }) {
  const player = useAudioPlayer({ uri });
  const status = useAudioPlayerStatus(player);
  const playing = Boolean(status?.playing);

  const toggle = () => {
    if (playing) {
      player.pause();
      return;
    }
    // Reaching the end leaves the player there; restart from the beginning.
    if (status?.duration && status.currentTime >= status.duration - 0.2) {
      player.seekTo(0);
    }
    player.play();
  };

  return (
    <View style={styles.previewRow}>
      <Pressable
        onPress={toggle}
        style={styles.playButton}
        accessibilityRole="button"
        accessibilityLabel={playing ? 'Pause the audio' : 'Play the audio'}
      >
        <Ionicons name={playing ? 'pause' : 'play'} size={16} color={colors.white} />
      </Pressable>
      <View style={{ flex: 1 }}>
        <Text style={styles.previewTitle} numberOfLines={1}>
          {fileName || 'Audio recording attached'}
        </Text>
        <Text style={styles.previewTime}>
          {clock(status?.currentTime || 0)} / {clock(status?.duration || 0)}
        </Text>
      </View>
      <Pressable
        onPress={onRemove}
        hitSlop={8}
        accessibilityRole="button"
        accessibilityLabel="Remove the audio"
      >
        <Ionicons name="trash-outline" size={18} color={colors.danger} />
      </Pressable>
    </View>
  );
}

/**
 * Attach one audio note, either by recording it here or by choosing a file the
 * student already has. Both paths end in the same evidence asset
 * (`{ uri, name, type, size, kind: 'audio' }`), so upload, storage and staff
 * playback need no separate mechanism.
 *
 * The recorder asks for the microphone permission only when it is used, so a
 * student who uploads a file is never asked for it.
 */
export default function AudioRecorder({ values = [], onAdd, onRemove, onError }) {
  const attached = Array.isArray(values) ? values : [];
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const [picking, setPicking] = useState(false);
  const [seconds, setSeconds] = useState(0);

  // A visible timer, so the student can see how long the note is while talking.
  // It also stops the recording at the limit, inside the timer callback rather
  // than in an effect, so one note cannot grow past the size budget.
  useEffect(() => {
    if (!recording) return undefined;
    const beganAt = Date.now();
    const timer = setInterval(() => {
      const next = Math.floor((Date.now() - beganAt) / 1000);
      setSeconds(next);
      if (next >= MAX_SECONDS) {
        clearInterval(timer);
        // Stopping the native recorder is the intended API call here.
        // eslint-disable-next-line react-hooks/immutability
        stop();
      }
    }, 1000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recording]);

  const start = async () => {
    setBusy(true);
    try {
      const permission = await requestRecordingPermissionsAsync();
      if (!permission.granted) {
        onError?.('Microphone access is needed to record audio evidence. Allow it in your phone settings, then try again.');
        return;
      }
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
      setSeconds(0);
      setRecording(true);
    } catch {
      onError?.('The microphone is not available on this device. You can upload an audio file instead.');
    } finally {
      setBusy(false);
    }
  };

  const stop = async () => {
    setRecording(false);
    setBusy(true);
    try {
      await recorder.stop();
      const uri = recorder.uri;
      if (!uri) {
        onError?.('The recording could not be saved. Please try again.');
        return;
      }
      onAdd?.({
        uri,
        name: `audio-${Date.now()}.m4a`,
        type: 'audio/m4a',
        kind: 'audio',
      });
    } catch {
      onError?.('The recording could not be saved. Please try again.');
    } finally {
      // Playback through the earpiece would sound broken; normal mode again.
      setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true }).catch(() => {});
      setBusy(false);
    }
  };

  const pickFile = async () => {
    setPicking(true);
    beginNativeActivity();
    try {
      const result = await DocumentPicker.getDocumentAsync({
        type: AUDIO_PICKER_TYPES,
        copyToCacheDirectory: true,
        // Several notes can belong to one concern, so the picker no longer
        // limits the student to a single file.
        multiple: true,
      });
      if (result.canceled) return;
      let rejected = '';
      (result.assets || []).forEach((asset) => {
        if (!asset?.uri) return;
        const name = asset.name || `audio-${Date.now()}.mp3`;
        if (!AUDIO_EXTENSIONS.includes(extensionOf(name))) {
          rejected = 'Choose audio files only: MP3, M4A, WAV, AAC or OGG.';
          return;
        }
        if (Number.isFinite(asset.size) && asset.size > MAX_EVIDENCE_BYTES) {
          rejected = `Each file must be ${MAX_EVIDENCE_MB} MB or smaller.`;
          return;
        }
        onAdd?.({
          uri: asset.uri,
          name,
          type: asset.mimeType || 'audio/mpeg',
          size: asset.size,
          kind: 'audio',
        });
      });
      if (rejected) onError?.(rejected);
    } catch {
      onError?.('The file picker could not open. Please try again.');
    } finally {
      endNativeActivity();
      setPicking(false);
    }
  };

  return (
    <View style={styles.panel}>
      {attached.length > 0 ? (
        <View style={styles.previewList}>
          {attached.map((asset, index) => (
            <AudioPreview
              key={`${asset.uri}-${index}`}
              uri={asset.uri}
              fileName={asset.name}
              onRemove={() => onRemove?.(asset, index)}
            />
          ))}
        </View>
      ) : null}

      <Text style={styles.panelTitle}>
        {attached.length ? 'Add another audio note' : 'Add audio evidence'}
      </Text>
      <Text style={styles.panelHint}>
        Record a note now, or attach recordings you already have (MP3, M4A, WAV,
        AAC or OGG, up to {MAX_EVIDENCE_MB} MB each). You can attach as many as
        you need.
      </Text>

      {Platform.OS === 'web' ? (
        <Text style={styles.note}>
          Recording works in the iCare app on your phone. In a browser, choose an audio
          file below.
        </Text>
      ) : (
        <View style={styles.recorderRow}>
          <View style={styles.recorderText}>
            <Text style={styles.recorderTitle}>
              {recording ? 'Recording…' : 'Record audio'}
            </Text>
            <Text style={styles.recorderHint}>
              {recording
                ? `${clock(seconds)} · tap Stop when you are done`
                : `Up to ${MAX_SECONDS / 60} minutes. Review it before you attach it.`}
            </Text>
          </View>

          {busy ? (
            <ActivityIndicator color={colors.brand700} />
          ) : (
            <Pressable
              onPress={recording ? stop : start}
              style={[styles.recordButton, recording && styles.recordButtonActive]}
              accessibilityRole="button"
              accessibilityLabel={recording ? 'Stop recording' : 'Start recording audio'}
            >
              <Ionicons
                name={recording ? 'stop' : 'mic'}
                size={18}
                color={recording ? colors.white : colors.brand700}
              />
            </Pressable>
          )}
        </View>
      )}

      <Pressable
        onPress={pickFile}
        disabled={picking || recording}
        style={({ pressed }) => [
          styles.uploadRow,
          (picking || recording) && styles.uploadDisabled,
          pressed && styles.uploadPressed,
        ]}
        accessibilityRole="button"
        accessibilityLabel="Upload an audio file from this phone"
      >
        {picking ? (
          <ActivityIndicator color={colors.brand700} size="small" />
        ) : (
          <Ionicons name="folder-open-outline" size={20} color={colors.brand700} />
        )}
        <View style={{ flex: 1 }}>
          <Text style={styles.uploadTitle}>Upload audio file</Text>
          <Text style={styles.uploadHint}>Choose an existing recording from this phone.</Text>
        </View>
        <Ionicons name="chevron-forward" size={16} color={colors.brand600} />
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  panel: { gap: spacing.sm },
  previewList: { gap: spacing.sm, marginBottom: spacing.xs },
  panelTitle: { fontSize: 13, fontFamily: fonts.semi, color: colors.textPrimary },
  panelHint: {
    fontSize: 11.5,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 16,
  },
  recorderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    padding: spacing.md,
    borderRadius: radii.sm,
    backgroundColor: 'rgba(255,255,255,0.65)',
    borderWidth: 1,
    borderColor: colors.lav400,
  },
  recorderText: { flex: 1, gap: 2 },
  recorderTitle: { fontSize: 13, fontFamily: fonts.semi, color: colors.textPrimary },
  recorderHint: {
    fontSize: 11.5,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 16,
  },
  recordButton: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: colors.lav100,
    alignItems: 'center',
    justifyContent: 'center',
  },
  recordButtonActive: { backgroundColor: colors.danger },
  uploadRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    padding: spacing.md,
    borderRadius: radii.sm,
    backgroundColor: 'rgba(255,255,255,0.65)',
    borderWidth: 1,
    borderColor: colors.lav400,
  },
  uploadPressed: { backgroundColor: 'rgba(255,255,255,0.85)' },
  uploadDisabled: { opacity: 0.6 },
  uploadTitle: { fontSize: 13, fontFamily: fonts.semi, color: colors.textPrimary },
  uploadHint: {
    fontSize: 11.5,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 16,
  },
  previewRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    padding: spacing.md,
    borderRadius: radii.sm,
    backgroundColor: 'rgba(255,255,255,0.8)',
    borderWidth: 1,
    borderColor: colors.lav400,
  },
  playButton: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: colors.brand700,
    alignItems: 'center',
    justifyContent: 'center',
  },
  previewTitle: { fontSize: 13, fontFamily: fonts.semi, color: colors.textPrimary },
  previewTime: { fontSize: 11.5, fontFamily: fonts.regular, color: colors.textMuted },
  note: {
    fontSize: 12,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 17,
  },
});
