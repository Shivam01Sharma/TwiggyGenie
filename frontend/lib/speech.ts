"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

// TypeScript has no type for this part of the Web Speech API yet. Only what is used here.
type Recognition = {
  lang: string;
  interimResults: boolean;
  onresult: ((event: { results: SpeechRecognitionResultList }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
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

const never = () => () => {};

/** Taken as supported while the server renders, so that nothing flashes in most browsers. */
export function useCanListen(): boolean {
  return useSyncExternalStore(
    never,
    () => recognitionClass() !== undefined,
    () => true,
  );
}

export function useCanSpeak(): boolean {
  return useSyncExternalStore(
    never,
    () => "speechSynthesis" in window,
    () => true,
  );
}

const TYPE_INSTEAD = "You can type your message instead.";
const UNSUPPORTED =
  "This browser cannot turn speech into text. Chrome, Edge and Safari can. " +
  "Everything also works by typing.";
const PROBLEMS: Record<string, string> = {
  "not-allowed": `The microphone is blocked. Allow it for this site in your browser. ${TYPE_INSTEAD}`,
  "service-not-allowed": `This browser does not allow speech input here. ${TYPE_INSTEAD}`,
  "audio-capture": `No microphone was found. ${TYPE_INSTEAD}`,
  "no-speech": "Nothing was heard. Press the microphone and try again.",
  "language-not-supported": "This browser cannot listen in that language. Try the other one.",
  network: `The browser's speech service cannot be reached. ${TYPE_INSTEAD}`,
};

/**
 * Speech to text. `onText` gets everything heard since the start, again and again as it grows.
 * `onDone` is called when the speaker has finished, not when listening was stopped by `stop`.
 */
export function useDictation(onText: (text: string) => void, onDone: () => void) {
  const [listening, setListening] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const current = useRef<Recognition | null>(null);

  const stop = useCallback(() => {
    const recognition = current.current;
    current.current = null; // results that still arrive are ignored
    recognition?.abort();
    setListening(false);
    setProblem(null);
  }, []);

  const start = useCallback(
    (language: string) => {
      const Recognizer = recognitionClass();
      if (!Recognizer) return setProblem(UNSUPPORTED);
      stop();
      const recognition = new Recognizer();
      recognition.lang = language;
      recognition.interimResults = true;
      recognition.onresult = ({ results }) => {
        if (current.current !== recognition) return;
        onText(Array.from(results, (result) => result[0].transcript.trim()).join(" "));
      };
      recognition.onerror = ({ error }) => {
        if (current.current !== recognition) return;
        setProblem(PROBLEMS[error] ?? `Speech input stopped working. ${TYPE_INSTEAD}`);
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
  return { listening, problem, start, stop };
}

const HINDI = /[\u0900-\u097f]/;

/** An answer as it should sound: no Markdown signs, and prices and amounts in words. */
function sayable(text: string): string {
  return text
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1") // a link: only its words
    .replace(/₹\s?([\d,]*\d)/g, (_, amount: string) => `${amount.replaceAll(",", "")} rupees`)
    .replace(/(\d+) x (?=\p{L})/gu, "$1 ")
    .replace(/^\s*(?:[-*+]|#+|>)\s+/gm, "")
    .replace(/[*_`~|]/g, "");
}

/** Text to speech, sentence by sentence: some browsers go silent in the middle of a long text. */
export function useSpeaker() {
  const [speaking, setSpeaking] = useState(false);
  // Also keeps the sentences alive: Chrome forgets the "end" event of one that nobody holds.
  const queue = useRef<SpeechSynthesisUtterance[]>([]);

  const hush = useCallback(() => {
    if (!queue.current.length) return;
    queue.current = [];
    window.speechSynthesis.cancel();
    setSpeaking(false);
  }, []);

  const speak = useCallback(
    (text: string) => {
      if (!("speechSynthesis" in window)) return;
      hush();
      const sentences = sayable(text)
        .split(/(?<=[.!?।])\s+|\n+/)
        .filter((part) => /[\p{L}\p{N}]/u.test(part));
      queue.current = sentences.map((sentence) => {
        const utterance = new SpeechSynthesisUtterance(sentence);
        utterance.lang = HINDI.test(sentence) ? "hi-IN" : "en-IN";
        const finished = () => {
          if (!queue.current.includes(utterance)) return; // it was stopped
          queue.current = queue.current.filter((other) => other !== utterance);
          if (!queue.current.length) setSpeaking(false);
        };
        utterance.onstart = () => queue.current.includes(utterance) && setSpeaking(true);
        utterance.onend = finished;
        utterance.onerror = finished;
        return utterance;
      });
      for (const utterance of queue.current) window.speechSynthesis.speak(utterance);
    },
    [hush],
  );

  useEffect(() => hush, [hush]);
  return { speaking, speak, hush };
}
