import { Ionicons } from '@expo/vector-icons';
import { fetch as expoFetch } from 'expo/fetch';
import { File, Paths } from 'expo-file-system';
import { useEffect, useState } from 'react';
import { ActivityIndicator, Image, Modal, Platform, Pressable, StyleSheet, Text, View } from 'react-native';

import { API_URL } from '../lib/config';
import { colors, fonts, radii, spacing } from '../theme/tokens';

/**
 * Evidence served by the API, loaded with the student's bearer token.
 *
 * The evidence endpoint is authenticated, and React Native's Image ignores the
 * `headers` source on some platforms while a browser <img> cannot send them at
 * all. That left the report's Evidence card as an empty white square. Here the
 * bytes are fetched first (with the token) and then handed to Image as a local
 * file (native) or an object URL (web), so the picture renders everywhere.
 */

const cache = new Map();

const EXTENSION_BY_MIME = {
  'image/jpeg': '.jpg',
  'image/jpg': '.jpg',
  'image/png': '.png',
  'image/webp': '.webp',
  'image/gif': '.gif',
};

function extensionFor(attachment) {
  const named = /\.[a-z0-9]{2,5}$/i.exec(attachment.original_name || '');
  if (named) return named[0].toLowerCase();
  return EXTENSION_BY_MIME[attachment.mime_type] || '.jpg';
}

async function loadEvidence(attachment, token) {
  const key = `${attachment.id}:${token ? token.slice(-12) : 'signed-out'}`;
  if (cache.has(key)) return cache.get(key);

  // `inline=1` asks the API for the image itself rather than a download
  // disposition. The bytes are the same either way, but this is the documented
  // way to read an attachment for display.
  const url = `${API_URL}${attachment.url}?inline=1`;
  const headers = token ? { Authorization: `Bearer ${token}` } : undefined;

  if (Platform.OS === 'web') {
    const response = await fetch(url, { headers });
    if (!response.ok) throw new Error('Could not load this image.');
    const objectUrl = URL.createObjectURL(await response.blob());
    cache.set(key, objectUrl);
    return objectUrl;
  }

  const file = new File(
    Paths.cache,
    `icare-evidence-${attachment.id}${extensionFor(attachment)}`,
  );
  if (file.exists && file.size > 0) {
    cache.set(key, file.uri);
    return file.uri;
  }

  // Expo's fetch reads the response bytes directly; the standard fetch on
  // Android does not always provide arrayBuffer/blob for a downloaded file.
  const response = await expoFetch(url, { headers });
  if (!response.ok) throw new Error('Could not load this image.');
  await file.write(await response.bytes());
  cache.set(key, file.uri);
  return file.uri;
}

export default function AuthImage({ attachment, token, style }) {
  const [uri, setUri] = useState(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let active = true;
    if (!attachment?.url) return undefined;
    loadEvidence(attachment, token)
      .then((next) => {
        if (active) setUri(next);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
    };
  }, [attachment, token]);

  if (failed || !attachment?.url) {
    return (
      <View style={[styles.fallback, style]}>
        <Ionicons name="image-off-outline" size={20} color={colors.brand700} />
        <Text style={styles.fallbackText} numberOfLines={2}>
          Image evidence could not be loaded
        </Text>
      </View>
    );
  }

  if (!uri) {
    return (
      <View style={[styles.loading, style]}>
        <ActivityIndicator color={colors.brand700} size="small" />
      </View>
    );
  }

  // The thumbnail is small, but the full image can be opened at once —
  // like the video evidence, which has player controls.
  return (
    <>
      <Pressable
        onPress={() => setOpen(true)}
        style={style}
        accessibilityRole="button"
        accessibilityLabel="Open evidence image in full"
      >
        <Image
          source={{ uri }}
          style={style}
          resizeMode="contain"
          onError={() => setFailed(true)}
          accessibilityLabel="Evidence attached to this report"
        />
      </Pressable>
      <Modal
        visible={open}
        transparent
        animationType="fade"
        onRequestClose={() => setOpen(false)}
        style={styles.modal}
      >
        <Pressable style={styles.modalOverlay} onPress={() => setOpen(false)}>
          <Ionicons name="close" size={24} color={colors.white} style={styles.modalClose} />
          <View style={styles.modalContent}>
            <Image
              source={{ uri }}
              style={styles.modalImage}
              resizeMode="contain"
              accessibilityLabel="Evidence image at full size"
            />
          </View>
        </Pressable>
      </Modal>
    </>
  );
}

const styles = StyleSheet.create({
  modal: { backgroundColor: 'rgba(0,0,0,0.85)' },
  modalOverlay: { flex: 1 },
  modalClose: { position: 'absolute', top: spacing.xl, right: spacing.xl },
  modalContent: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: spacing.lg,
  },
  modalImage: { width: '100%', height: '100%' },
  loading: {
    backgroundColor: colors.lav100,
    borderRadius: radii.sm,
    alignItems: 'center',
    justifyContent: 'center',
  },
  fallback: {
    width: 96,
    height: 96,
    borderRadius: radii.sm,
    backgroundColor: colors.lav100,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
    paddingHorizontal: 6,
  },
  fallbackText: {
    fontSize: 10,
    fontFamily: fonts.medium,
    color: colors.textSecondary,
    textAlign: 'center',
  },
});
