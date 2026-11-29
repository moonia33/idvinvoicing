import type { InvoiceLine, Service } from './types';

export const FREQ_MONTHS: Record<string, number> = { monthly: 1, quarterly: 3, yearly: 12 };

export type EditorLine = {
	description: string;
	quantity: string;
	unit: string;
	unit_price: string;
	service_id: string;
};

export const emptyLine = (): EditorLine => ({
	description: '',
	quantity: '1',
	unit: 'vnt.',
	unit_price: '',
	service_id: ''
});

export function toEditorLines(lines: InvoiceLine[], services: Service[]): EditorLine[] {
	if (lines.length === 0) return [emptyLine()];
	return lines.map((l) => ({
		description: l.description,
		quantity: String(Number(l.quantity)),
		unit: l.unit,
		unit_price: l.unit_price,
		service_id: String(services.find((s) => s.name === l.description)?.id ?? '')
	}));
}

export function toLinePayload(lines: EditorLine[]) {
	return lines.map((l) => ({
		description: l.description.trim(),
		quantity: l.quantity || '1',
		unit: l.unit,
		unit_price: l.unit_price
	}));
}

export function linesTotal(lines: EditorLine[]): number {
	return lines.reduce((s, l) => s + (Number(l.quantity) || 0) * (Number(l.unit_price) || 0), 0);
}

const pad = (n: number) => String(n).padStart(2, '0');

/** Pridėti mėnesių, paskutinė mėnesio diena apkarpoma (sausio 31 + 1 = vasario 28). */
export function addMonths(iso: string, months: number): string {
	const [y, m, d] = iso.split('-').map(Number);
	const total = y * 12 + (m - 1) + months;
	const ny = Math.floor(total / 12);
	const nm = (total % 12) + 1;
	const last = new Date(Date.UTC(ny, nm, 0)).getUTCDate();
	return `${ny}-${pad(nm)}-${pad(Math.min(d, last))}`;
}

/** Kita vykdymo data pagal sąskaitos datą: pirmas periodas, kuris dar neprabėgo. */
export function nextRunFrom(issueDate: string, months: number, today: string): string {
	let next = addMonths(issueDate, months);
	while (next < today) next = addMonths(next, months);
	return next;
}

export function daysBetween(from: string, to: string): number {
	return Math.round((Date.parse(to) - Date.parse(from)) / 86_400_000);
}
