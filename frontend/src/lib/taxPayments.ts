import { api } from '#lib/api';
import { fmtDate, fmtEur } from '#lib/format';
import type { Contact, TaxDuplicates, TaxKind, Transfer } from '#lib/types';

export const TAX_LABELS: Record<TaxKind, string> = { gpm: 'GPM', vsd: 'VSD', psd: 'PSD' };
export const TAX_INSTITUTIONS: Record<TaxKind, 'vmi' | 'sodra'> = {
	gpm: 'vmi',
	vsd: 'sodra',
	psd: 'sodra'
};

function findDuplicates(
	kind: TaxKind,
	amount: string,
	date: string,
	extra: { exclude_entry_id?: number; transfer_id?: number } = {}
) {
	const qs = new URLSearchParams({ tax_kind: kind, amount, date });
	for (const [k, v] of Object.entries(extra)) if (v) qs.set(k, String(v));
	return api<TaxDuplicates>(`/taxes/duplicates?${qs}`);
}

/** Ranka įvedamai įmokai: null – atšaukta, true – vartotojas patvirtino dublikatą. */
export async function confirmManualTax(
	kind: TaxKind,
	amount: string,
	date: string,
	excludeEntryId?: number
): Promise<boolean | null> {
	const dup = await findDuplicates(kind, amount, date, { exclude_entry_id: excludeEntryId });
	if (!dup.entries.length && !dup.transfers.length) return false;
	const lines = [
		...dup.transfers.map(
			(t) => `• nesusietas banko mokėjimas ${fmtDate(t.date)}, ${fmtEur(t.amount)}`
		),
		...dup.entries.map((e) => `• žurnale ${fmtDate(e.date)}, ${fmtEur(e.amount)}`)
	];
	const hint = dup.transfers.length
		? '\nJei tai tas pats mokėjimas, atšaukite ir susiekite banko mokėjimą.'
		: '';
	const ok = confirm(
		`Šį mėnesį jau yra tokia pati ${TAX_LABELS[kind]} įmoka:\n${lines.join('\n')}\n${hint}\n\nVis tiek įvesti kaip atskirą įmoką?`
	);
	return ok ? true : null;
}

/** Banko mokėjimas → mokesčio įmoka; jei ta pati įmoka jau įvesta ranka, pasiūlo susieti. */
export async function taxFromTransfer(
	t: { id: number; amount: string; date: string },
	kind: TaxKind,
	taxYear: number | null
): Promise<Transfer | null> {
	const body: Record<string, unknown> = {
		kind: 'expense',
		tax_kind: kind,
		tax_year: taxYear,
		deductible: kind !== 'gpm'
	};
	const dup = await findDuplicates(kind, t.amount, t.date, { transfer_id: t.id });
	if (dup.entries.length) {
		const entry = dup.entries.find((e) => {
			const label = `${TAX_LABELS[kind]} įmoka ${fmtDate(e.date)}, ${fmtEur(e.amount)}`;
			return confirm(
				`Žurnale jau įvesta ${label}.\nSusieti mokėjimą su ja (naujas įrašas nekuriamas)?`
			);
		});
		if (entry) body.link_entry_id = entry.id;
		else if (confirm('Sukurti atskirą įrašą? Tada ši įmoka bus įskaityta du kartus.'))
			body.confirm_duplicate = true;
		else return null;
	}
	return api<Transfer>(`/transfers/${t.id}/ledger`, { method: 'POST', body });
}

/** Mokėjimo kontragentai: gautiems – klientai, sumokėtiems – tiekėjai ir VMI / Sodra. */
export async function paymentContacts(direction: 'in' | 'out'): Promise<Contact[]> {
	if (direction === 'in') return api<Contact[]>('/clients');
	const all = await api<Contact[]>('/counterparties');
	return all.filter((c) => c.is_supplier || c.institution);
}
