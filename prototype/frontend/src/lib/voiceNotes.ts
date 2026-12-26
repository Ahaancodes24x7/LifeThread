/**
 * Family voice notes: recorded on this device, stored ONLY in this browser's IndexedDB, never uploaded.
 * Keyed by account (same rule as the Promise Graph), so two people on one browser don't see each other's.
 */
export interface VoiceNote {
  id: string;
  owner_key: string;      // storeKey of the account or guest
  thread_id: string;
  contributor: string;    // who is speaking
  relationship: string;
  consent: { own_voice: boolean; device_only: boolean; can_delete: boolean; at: string };
  created_at: string;
  seconds: number;
  audio: Blob;
}

const DB = "lifethread-voice";
const STORE = "notes";

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1);
    req.onupgradeneeded = () => {
      const s = req.result.createObjectStore(STORE, { keyPath: "id" });
      s.createIndex("owner_key", "owner_key");
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function run<T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await open();
  return new Promise<T>((resolve, reject) => {
    const tx = db.transaction(STORE, mode);
    const req = fn(tx.objectStore(STORE));
    tx.oncomplete = () => { db.close(); resolve(req.result); };
    tx.onerror = () => { db.close(); reject(tx.error); };
  });
}

export const listNotes = (ownerKey: string) =>
  run<VoiceNote[]>("readonly", (s) => s.index("owner_key").getAll(ownerKey)).catch(() => [] as VoiceNote[]);

export const saveNote = (n: VoiceNote) => run("readwrite", (s) => s.put(n));

export const deleteNote = (id: string) => run("readwrite", (s) => s.delete(id));

export async function deleteAllNotes(ownerKey: string): Promise<number> {
  const notes = await listNotes(ownerKey);
  for (const n of notes) await deleteNote(n.id);
  return notes.length;
}
