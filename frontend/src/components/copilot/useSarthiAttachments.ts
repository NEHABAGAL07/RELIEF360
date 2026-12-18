import { useCallback, useEffect, useRef, useState } from 'react';
import type { SarthiAttachment } from './copilotTypes';
import {
  classifySarthiFile,
  makeSarthiId,
  MAX_SARTHI_ATTACHMENTS,
} from './sarthiHelpers';

export function useSarthiAttachments() {
  const [attachments, setAttachments] = useState<SarthiAttachment[]>([]);
  const [fileNotice, setFileNotice] = useState<string | null>(null);
  const previewUrlsRef = useRef<Set<string>>(new Set());

  const revokePreviewUrl = useCallback((url?: string) => {
    if (!url) return;
    if (typeof URL !== 'undefined' && typeof URL.revokeObjectURL === 'function') {
      URL.revokeObjectURL(url);
    }
    previewUrlsRef.current.delete(url);
  }, []);

  useEffect(() => {
    const urls = previewUrlsRef.current;
    return () => {
      for (const url of urls) {
        if (typeof URL !== 'undefined' && typeof URL.revokeObjectURL === 'function') {
          URL.revokeObjectURL(url);
        }
      }
      urls.clear();
    };
  }, []);

  const addSelectedFiles = useCallback((fileList: FileList | File[]) => {
    const incoming = Array.from(fileList);
    if (incoming.length === 0) return;

    const errors: string[] = [];
    setAttachments((prev) => {
      const next = [...prev];
      for (const file of incoming) {
        if (next.length >= MAX_SARTHI_ATTACHMENTS) {
          errors.push(`Maximum ${MAX_SARTHI_ATTACHMENTS} files can be attached per message.`);
          break;
        }
        const check = classifySarthiFile(file);
        if (check.error || !check.attachment) {
          if (check.error) errors.push(check.error);
          continue;
        }
        let previewUrl: string | undefined;
        if (
          check.attachment.kind === 'image' &&
          typeof URL !== 'undefined' &&
          typeof URL.createObjectURL === 'function'
        ) {
          previewUrl = URL.createObjectURL(file);
          previewUrlsRef.current.add(previewUrl);
        }
        next.push({
          ...check.attachment,
          id: makeSarthiId('att'),
          previewUrl,
        });
      }
      return next;
    });
    setFileNotice(errors.length > 0 ? errors[0] : null);
  }, []);

  const removeAttachment = useCallback(
    (attId: string) => {
      setAttachments((prev) => {
        const target = prev.find((item) => item.id === attId);
        if (target?.previewUrl) revokePreviewUrl(target.previewUrl);
        return prev.filter((item) => item.id !== attId);
      });
    },
    [revokePreviewUrl]
  );

  const clearAttachedDrafts = useCallback(() => {
    setAttachments((prev) => {
      for (const item of prev) {
        if (item.previewUrl) revokePreviewUrl(item.previewUrl);
      }
      return [];
    });
    setFileNotice(null);
  }, [revokePreviewUrl]);

  return {
    attachments,
    fileNotice,
    setFileNotice,
    addSelectedFiles,
    removeAttachment,
    clearAttachedDrafts,
  };
}
