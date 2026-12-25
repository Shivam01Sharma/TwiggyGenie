"use client";

import { useCallback, useEffect, useRef, useState } from "react";

// TypeScript has no type for this part of the Web Speech API yet. Only what is used here.
type Recognition = {
  lang: string;
  interimResults: boolean;
  onresult: ((event: { results: SpeechRecognitionResultList }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  abort: () => void;
};
type RecognitionClass = new () => Recognition;

function recognitionClass(): RecognitionClass | undefined {
  const scope = window as { SpeechRecognition?: RecognitionClass } & {
    webkitSpeechRecognition?: RecognitionClass;
  };
  return scope.SpeechRecognition ?? scope.webkitSpeechRecognition;
}

/**
 * Speech to text. `onText` gets everything heard since the start, again and again as it grows.
 * `onDone` is called when the speaker has finished, not when listening was stopped by `stop`.
 */
export function useDictation(onText: (text: string) => void, onDone: () => void) {
  const [listening, setListening] = useState(false);
  const current = useRef<Recognition | null>(null);

  const stop = useCallback(() => {
    const recognition = current.current;
    current.current = null; // results that still arrive are ignored
    recognition?.abort();
    setListening(false);
  }, []);

  const start = useCallback(
    (language: string) => {
      const Recognizer = recognitionClass();
      if (!Recognizer) return;
      stop();
      const recognition = new Recognizer();
      recognition.lang = language;
      recognition.interimResults = true;
      recognition.onresult = ({ results }) => {
        if (current.current !== recognition) return;
        onText(Array.from(results, (result) => result[0].transcript.trim()).join(" "));
      };
      recognition.onend = () => {
        if (current.current !== recognition) return;
        current.current = null;
        setListening(false);
        onDone();
      };
      current.current = recognition;
      recognition.start();
      setListening(true);
    },
    [onText, onDone, stop],
  );

  useEffect(() => stop, [stop]);
  return { listening, start, stop };
}
