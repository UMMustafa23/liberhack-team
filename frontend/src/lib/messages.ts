// Всички текстове на интерфейса (български). Ключовете са на английски.
import type { BusinessCategory, BusinessRole, Currency, Weekday } from "@/lib/types";

export const t = {
  appName: "GrowthBuddy AI",
  tagline: "AI помощник за растежа на малкия бизнес",

  common: {
    loading: "Зареждане…",
    networkError: "Няма връзка със сървъра. Проверете интернет връзката и опитайте отново.",
    unexpectedError: "Възникна неочаквана грешка. Опитайте отново.",
    tooManyRequests: "Твърде много опити. Изчакайте малко и опитайте отново.",
    optional: "по избор",
    cancel: "Отказ",
  },

  auth: {
    email: "Имейл",
    password: "Парола",
    passwordConfirm: "Повторете паролата",
    firstName: "Име",
    lastName: "Фамилия",
    passwordHint: "Поне 8 знака; да не е само от цифри или твърде лесна.",

    loginTitle: "Вход",
    loginSubmit: "Вход",
    loginNoAccount: "Нямате профил?",
    loginToRegister: "Регистрация",
    forgotPasswordLink: "Забравена парола?",

    registerTitle: "Създаване на профил",
    registerSubmit: "Създай профил",
    registerHasAccount: "Вече имате профил?",
    registerToLogin: "Вход",

    forgotTitle: "Забравена парола",
    forgotIntro: "Въведете имейла си и ще ви изпратим линк за нова парола.",
    forgotSubmit: "Изпрати линк",
    forgotSent:
      "Ако има профил с този имейл, изпратихме инструкции за нова парола. Проверете пощата си.",
    backToLogin: "Обратно към вход",

    resetTitle: "Нова парола",
    newPassword: "Нова парола",
    newPasswordConfirm: "Повторете новата парола",
    resetSubmit: "Запази новата парола",
    resetDone: "Паролата е сменена. Вече можете да влезете с новата парола.",
    resetInvalidLink: "Линкът за нова парола е невалиден или е изтекъл.",
    resetRequestNew: "Поискай нов линк",

    logout: "Изход",
  },

  onboarding: {
    title: "Да опознаем вашия бизнес",
    intro:
      "Тези данни помагат на GrowthBuddy да анализира числата и да дава препоръки, подходящи за вас.",
    addAnotherTitle: "Нов бизнес",
    name: "Име на бизнеса",
    category: "Вид бизнес",
    description: "Кратко описание",
    descriptionPlaceholder: "Какво предлагате, на кого и с какво се отличавате",
    city: "Град",
    country: "Държава (код)",
    countryHint: "Двубуквен код по ISO, напр. BG.",
    currency: "Валута",
    workingDays: "Работни дни",
    submit: "Продължи",
  },

  app: {
    business: "Бизнес",
    addBusiness: "+ Нов бизнес",
    dashboardTitle: "Табло",
    dashboardPlaceholder:
      "Тук ще са основните показатели на бизнеса. Таблото се подготвя.",
  },

  categories: {
    bakery: "Пекарна",
    cafe: "Кафене",
    restaurant: "Ресторант",
    retail: "Магазин",
    beauty: "Салон за красота",
    services: "Услуги",
    other: "Друго",
  } satisfies Record<BusinessCategory, string>,

  currencies: {
    EUR: "Евро (EUR)",
    BGN: "Български лев (BGN)",
    USD: "Щатски долар (USD)",
    GBP: "Британска лира (GBP)",
  } satisfies Record<Currency, string>,

  weekdaysShort: {
    0: "Пн",
    1: "Вт",
    2: "Ср",
    3: "Чт",
    4: "Пт",
    5: "Сб",
    6: "Нд",
  } satisfies Record<Weekday, string>,

  roles: {
    owner: "Собственик",
    editor: "Редактор",
    viewer: "Наблюдател",
  } satisfies Record<BusinessRole, string>,
} as const;
