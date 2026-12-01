import type { ICache } from '@auth0/auth0-react';

/** Store only SDK session data and fence stale tabs after logout or a user switch. */
export class PreviewAuthCache implements ICache {
	readonly generationKey: string;
	private readonly storage: Storage;
	private readonly namespace: string;
	private generation: string;
	private readonly temporary = new Map<string, unknown>();

	constructor(storage: Storage, namespace: string) {
		this.storage = storage;
		this.namespace = namespace;
		this.generationKey = `${namespace}:generation`;
		this.generation = this.currentGeneration();
	}

	private currentGeneration() { return this.storage.getItem(this.generationKey) ?? 'initial'; }
	private get current() { return this.generation === this.currentGeneration(); }
	private get prefix() { return `${this.namespace}:cache:${this.generation}:`; }

	private storedKeys(prefix: string) {
		return Array.from({ length: this.storage.length }, (_, index) => this.storage.key(index))
			.filter((key): key is string => Boolean(key?.startsWith(prefix)));
	}

	startNewSession() {
		const prefix = `${this.namespace}:cache:${this.currentGeneration()}:`;
		const generation = crypto.randomUUID();
		this.storage.setItem(this.generationKey, generation);
		this.generation = generation;
		this.temporary.clear();
		for (const key of this.storedKeys(prefix)) this.storage.removeItem(key);
	}
	clearSavedSession() {
		this.temporary.clear();
		if (this.storedKeys(`${this.namespace}:cache:${this.currentGeneration()}:`).length) this.startNewSession();
	}

	set<T>(key: string, entry: T) {
		if (!this.current) return;
		if (key.includes('create:me:connected_accounts') || key.includes('delete:me:connected_accounts')) this.temporary.set(key, entry);
		else {
			const storedKey = this.prefix + key;
			this.storage.setItem(storedKey, JSON.stringify(entry));
			if (!this.current) this.storage.removeItem(storedKey);
		}
	}

	get<T>(key: string): T | undefined {
		if (!this.current) return undefined;
		if (this.temporary.has(key)) return this.temporary.get(key) as T;
		const raw = this.storage.getItem(this.prefix + key);
		return raw === null ? undefined : JSON.parse(raw) as T;
	}

	remove(key: string) {
		this.temporary.delete(key);
		this.storage.removeItem(this.prefix + key);
	}

	allKeys() {
		if (!this.current) return [];
		return [...this.storedKeys(this.prefix).map((key) => key.slice(this.prefix.length)), ...this.temporary.keys()];
	}
}
