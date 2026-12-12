import { useMocks } from "../../lib/api";

// Домен .example зарезервирован: вымышленный адрес не совпадёт с чужим реальным ящиком.
const demoEmail = "team@readflags.example";
const contact = process.env.NEXT_PUBLIC_PRIVACY_EMAIL?.trim();

export default function PrivacyPage() {
  return (
    <article className="panel mx-auto grid max-w-2xl gap-4 p-6 sm:p-9">
      <h1 className="text-3xl font-extrabold tracking-tight">Обработка персональных данных</h1>
      <p>Для листа ожидания мы запрашиваем только адрес электронной почты. Он нужен, чтобы сообщить о запуске подписки Read Flags.</p>
      {useMocks ? (
        <p>В демо почта используется только для проверки формы. Вымышленный пример адреса команды — {demoEmail}.</p>
      ) : contact ? (
        <p>Чтобы попросить удалить адрес, напиши команде Read Flags на <a className="underline" href={`mailto:${contact}`}>{contact}</a>.</p>
      ) : (
        <p>Команда Read Flags укажет адрес для запросов на удаление почты перед запуском листа ожидания.</p>
      )}
    </article>
  );
}
