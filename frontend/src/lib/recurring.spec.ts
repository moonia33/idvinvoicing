import { describe, expect, it } from 'vitest';
import { addMonths, daysBetween, linesTotal, nextRunFrom, toEditorLines } from './recurring';

describe('addMonths', () => {
	it('apkarpo mėnesio pabaigą ir pereina per metus', () => {
		expect(addMonths('2026-01-31', 1)).toBe('2026-02-28');
		expect(addMonths('2026-12-15', 1)).toBe('2027-01-15');
		expect(addMonths('2026-11-30', 3)).toBe('2027-02-28');
		expect(addMonths('2026-01-15', 12)).toBe('2027-01-15');
	});
});

describe('nextRunFrom', () => {
	it('grąžina pirmą neprabėgusį periodą', () => {
		expect(nextRunFrom('2026-11-10', 1, '2026-11-29')).toBe('2026-12-10');
		expect(nextRunFrom('2026-08-10', 1, '2026-11-29')).toBe('2026-12-10');
		expect(nextRunFrom('2026-09-29', 1, '2026-11-29')).toBe('2026-11-29');
	});
});

describe('eilutės', () => {
	it('suskaičiuoja sumą ir susieja paslaugą pagal pavadinimą', () => {
		const services = [
			{
				id: 7,
				code: '',
				name: 'Priežiūra',
				category_id: null,
				unit: 'val.',
				unit_price: '30.00',
				is_sale: true,
				is_purchase: false,
				active: true
			}
		];
		const lines = toEditorLines(
			[
				{ description: 'Priežiūra', quantity: '2.000', unit: 'val.', unit_price: '30.00' },
				{ description: 'Kita', quantity: '1.000', unit: 'vnt.', unit_price: '5.50' }
			],
			services
		);
		expect(lines[0].service_id).toBe('7');
		expect(lines[0].quantity).toBe('2');
		expect(lines[1].service_id).toBe('');
		expect(linesTotal(lines)).toBe(65.5);
		expect(daysBetween('2026-11-01', '2026-11-15')).toBe(14);
	});
});
