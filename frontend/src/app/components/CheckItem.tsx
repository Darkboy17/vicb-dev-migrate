/**
 * @param condition - condition: A boolean indicating whether the check passed or failed.
 * @param label - label: A string describing the check.
 * This component displays a checkmark or cross icon based on the condition,
 * along with the label text.
 * @returns {JSX.Element} - The rendered check item
 */
export default function CheckItem({ condition, label }: { condition: boolean; label: string }) {
    return (
        <li className="flex items-start gap-2">
            <span className={`text-xl ${condition ? 'text-green-600' : 'text-red-600'}`}>
                {condition ? '✅' : '❌'}
            </span>
            <span className="text-gray-800">{label}</span>
        </li>
    );
}