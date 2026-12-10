import type { FileReference } from "../types";

const transientFiles = new Map<string, Blob>();
const storeName = "files";

export type StoredAttachment = { data: Blob; temporary: boolean } | null;

function openAttachments(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("brandzyla-mail-attachments", 1);
    request.onupgradeneeded = () => request.result.createObjectStore(storeName);
    let blocked = false;
    request.onblocked = () => {
      blocked = true;
      reject(new Error("Attachment storage is blocked by another tab."));
    };
    request.onsuccess = () => {
      const database = request.result;
      database.onversionchange = () => database.close();
      if (blocked) database.close();
      else resolve(database);
    };
    request.onerror = () => reject(request.error);
  });
}

async function transaction<T>(mode: IDBTransactionMode, operation: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const database = await openAttachments();
  try {
    return await new Promise<T>((resolve, reject) => {
      const tx = database.transaction(storeName, mode);
      const request = operation(tx.objectStore(storeName));
      tx.oncomplete = () => resolve(request.result);
      tx.onabort = () => reject(tx.error);
      tx.onerror = () => reject(tx.error);
    });
  } finally {
    database.close();
  }
}

export async function saveAttachment(id: string, file: Blob): Promise<boolean> {
  transientFiles.set(id, file);
  try {
    await transaction("readwrite", (store) => store.put(file, id));
    transientFiles.delete(id);
    return true;
  } catch {
    return false;
  }
}

export async function loadAttachment({ id, size }: Pick<FileReference, "id" | "size">): Promise<StoredAttachment> {
  const temporary = transientFiles.get(id);
  if (temporary) return temporary.size === size ? { data: temporary, temporary: true } : null;
  try {
    const data: unknown = await transaction("readonly", (store) => store.get(id));
    return data instanceof Blob && data.size === size ? { data, temporary: false } : null;
  } catch {
    return null;
  }
}

export async function deleteAttachment(id: string): Promise<boolean> {
  transientFiles.delete(id);
  try {
    await transaction("readwrite", (store) => store.delete(id));
    return true;
  } catch {
    return false;
  }
}
