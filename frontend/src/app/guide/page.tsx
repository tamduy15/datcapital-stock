import { PageShell } from "@/components/layout/page-shell";
import {
  ArrowDownRight,
  ArrowUpRight,
  CheckCircle2,
  CircleAlert,
  Target,
  TrendingDown,
  TrendingUp,
  type LucideIcon,
} from "lucide-react";

export default function GuidePage() {
  return (
    <PageShell
      title="Hướng dẫn sử dụng hệ thống"
      description="Giải thích đầy đủ cách đọc tín hiệu mua bán, target, stoploss, trailing stop, chart, watchlist và screener trong DatCapital Stock."
    >
      <section className="liquid-glass rounded-[30px] p-6 md:p-8">
        <div className="flex flex-wrap items-center gap-3">
          <span className="rounded-full bg-emerald-400/12 px-3 py-1 text-sm font-medium text-emerald-300">
            Mua đáy – Bán đỉnh
          </span>
          <span className="rounded-full bg-cyan-400/12 px-3 py-1 text-sm font-medium text-cyan-300">
            Trading ngắn hạn & trung hạn
          </span>
          <span className="rounded-full bg-amber-400/12 px-3 py-1 text-sm font-medium text-amber-300">
            Quản trị vốn & quản trị rủi ro
          </span>
        </div>

        <h1 className="mt-4 text-3xl font-semibold text-white md:text-5xl">
          Cách đọc tín hiệu và sử dụng hệ thống hiệu quả
        </h1>

        <p className="mt-4 max-w-4xl text-base leading-8 text-slate-300">
          DatCapital Stock được thiết kế để giúp bạn nhìn nhanh trạng thái cổ phiếu,
          biết khi nào nên quan sát, khi nào có thể mở vị thế, khi nào nên tiếp tục
          nắm giữ và khi nào cần ưu tiên phòng thủ. Hệ thống không chỉ hiển thị BUY,
          HOLD, SELL mà còn đi kèm loại tín hiệu, vùng nền giá, target, stoploss,
          trailing stop và phần diễn giải hành động ưu tiên tại từng thời điểm.
        </p>

        <p className="mt-3 max-w-4xl text-base leading-8 text-slate-400">
          Nguyên tắc cốt lõi của hệ thống là{" "}
          <span className="font-semibold text-white">
            mua đúng tín hiệu, đi đúng tỷ trọng, giữ đúng xu hướng và bán đúng kỷ luật
          </span>
          . Tín hiệu mua chỉ thực sự hiệu quả khi đi cùng bối cảnh nền giá, xu hướng,
          thanh khoản và quản trị rủi ro.
        </p>
      </section>

      <section className="grid grid-cols-1 gap-5 xl:grid-cols-3">
        <SummaryCard
          tone="emerald"
          icon={TrendingUp}
          title="BUY"
          content="Trạng thái có tín hiệu hoặc bối cảnh phù hợp để xem xét mở vị thế. Ưu tiên đọc thêm loại tín hiệu BUY1, BUY2, BUY3 và vị trí giá so với nền giá, MA, trailing stop."
        />
        <SummaryCard
          tone="cyan"
          icon={Target}
          title="HOLD"
          content="Trạng thái đang giữ theo hệ thống. Mục tiêu chính là quản trị vị thế, theo dõi trailing stop, target và phản ứng giá thay vì mua đuổi."
        />
        <SummaryCard
          tone="rose"
          icon={TrendingDown}
          title="SELL"
          content="Trạng thái ưu tiên phòng thủ. Khi hệ thống báo SELL hoặc giá vi phạm stoploss, trailing stop, trọng tâm chuyển sang bảo toàn vốn và giảm rủi ro."
        />
      </section>

      <section className="liquid-glass rounded-[30px] p-6 md:p-8">
        <h2 className="text-2xl font-semibold text-white">
          1. Các tín hiệu mua trong hệ thống
        </h2>
        <p className="mt-3 text-base leading-8 text-slate-300">
          Hệ thống chia tín hiệu mua thành nhiều cấp độ, phản ánh các thời điểm khác
          nhau trong quá trình hình thành xu hướng tăng. Mỗi loại tín hiệu đều có ý
          nghĩa riêng và nên được đọc cùng bối cảnh nền giá, khối lượng và xu hướng lớn.
        </p>

        <div className="mt-6 grid grid-cols-1 gap-4 xl:grid-cols-2">
          <SignalCard
            badge="BUY1"
            badgeClass="bg-emerald-400/12 text-emerald-300"
            icon={ArrowUpRight}
            iconClass="text-emerald-300"
            title="Điểm mua số 1 – mũi tên xanh lá"
            description="Đây là điểm mua sớm. BUY1 xuất hiện khi giá cắt lên hoặc bật lên từ các đường MA quan trọng như MA10, MA20, MA50 hoặc trong chart trung hạn là MA20, MA50, Trailing Stop."
            action="Phù hợp để mua thăm dò, ưu tiên tỷ trọng nhỏ trước, sau đó quan sát phản ứng giá và thanh khoản."
            note="Tỷ trọng tham khảo: khoảng 30% vốn cho nhịp vào đầu tiên."
          />

          <SignalCard
            badge="BUY2"
            badgeClass="bg-sky-400/12 text-sky-300"
            icon={ArrowUpRight}
            iconClass="text-sky-300"
            title="Điểm mua số 2 – mũi tên xanh dương"
            description="BUY2 là điểm mua kiểu Pocket Pivot hoặc điểm gia tăng khi giá bật lên, cắt lên từ vùng MA với thanh khoản mạnh. Đây là tín hiệu mạnh hơn BUY1 vì có xác nhận tốt hơn từ volume."
            action="Thường dùng để gia tăng vị thế khi cổ phiếu cho thấy dòng tiền vào rõ hơn và xác suất đi tiếp cao hơn."
            note="Tỷ trọng tham khảo: khoảng 40%."
          />

          <SignalCard
            badge="BUY3"
            badgeClass="bg-fuchsia-400/12 text-fuchsia-300"
            icon={ArrowUpRight}
            iconClass="text-fuchsia-300"
            title="Điểm mua số 3 – mũi tên tím"
            description="BUY3 là tín hiệu breakout vượt đỉnh nền giá. Đây thường là giai đoạn cổ phiếu xác nhận thoát nền và bắt đầu bước vào sóng tăng rõ ràng hơn."
            action="Phù hợp để hoàn thiện vị thế khi nền giá đủ đẹp, điểm breakout rõ và thanh khoản xác nhận."
            note="Đây là điểm mua vượt đỉnh nền giá, mang tính quyết định hơn so với BUY1."
          />

          <SignalCard
            badge="BUY3 STRONG"
            badgeClass="bg-amber-400/12 text-amber-300"
            icon={ArrowUpRight}
            iconClass="text-amber-300"
            title="Điểm mua số 3 màu vàng – breakout mạnh"
            description="Đây là phiên bản mạnh nhất của BUY3. Tín hiệu này xuất hiện khi cổ phiếu breakout khỏi nền giá chặt, có dải nền xanh hỗ trợ và xu hướng lớn đang rất tích cực."
            action="Đây thường là điểm mua quyết định khi cổ phiếu chuẩn bị vào xu hướng tăng mạnh. Có thể ưu tiên tỷ trọng cao hơn so với các loại BUY trước đó."
            note="Tỷ trọng tham khảo: khoảng 50–70% nếu bối cảnh đủ mạnh."
          />
        </div>
      </section>

      <section className="liquid-glass rounded-[30px] p-6 md:p-8">
        <h2 className="text-2xl font-semibold text-white">
          2. Các tín hiệu bán và nguyên tắc phòng thủ
        </h2>
        <p className="mt-3 text-base leading-8 text-slate-300">
          Tín hiệu bán quan trọng không kém tín hiệu mua. Mục tiêu của tín hiệu bán là
          giúp bạn tránh bị kẹp hàng, giảm thua lỗ sâu và bảo vệ phần lợi nhuận đã có.
          Quy tắc cốt lõi là{" "}
          <span className="font-semibold text-white">tuân thủ tỷ trọng bán và stoploss</span>.
        </p>

        <div className="mt-6 grid grid-cols-1 gap-4 xl:grid-cols-2">
          <SignalCard
            badge="SELL1"
            badgeClass="bg-rose-400/12 text-rose-300"
            icon={ArrowDownRight}
            iconClass="text-rose-300"
            title="Điểm bán số 1 – mũi tên đỏ"
            description="SELL1 thường xuất hiện khi giá bắt đầu gãy các vùng hỗ trợ động như MA20, MA50 hoặc trailing stop tùy hệ thống đang dùng."
            action="Ưu tiên giảm tỷ trọng từng phần, giảm bớt rủi ro nhưng chưa nhất thiết thoát toàn bộ vị thế ngay."
            note="Tỷ trọng tham khảo: bán khoảng 50%."
          />

          <SignalCard
            badge="SELL2"
            badgeClass="bg-rose-500/15 text-rose-200"
            icon={ArrowDownRight}
            iconClass="text-rose-200"
            title="Điểm bán số 2 – mũi tên đỏ mạnh hơn"
            description="SELL2 là tín hiệu xác nhận xu hướng suy yếu rõ hơn. Đây là lúc hệ thống yêu cầu ưu tiên bán dứt khoát và không tiếp tục cố giữ kỳ vọng."
            action="Ưu tiên thoát nốt phần còn lại của vị thế nếu chưa xử lý hết ở SELL1."
            note="Tỷ trọng tham khảo: bán 100%."
          />
        </div>

        <div className="mt-5 rounded-[24px] border border-rose-400/15 bg-rose-500/8 p-5">
          <div className="flex items-start gap-3">
            <CircleAlert className="mt-0.5 h-5 w-5 text-rose-300" />
            <div>
              <div className="text-base font-semibold text-rose-200">
                Nguyên tắc quan trọng nhất: tuân thủ stoploss
              </div>
              <p className="mt-2 text-sm leading-7 text-rose-100/85">
                Với giao dịch ngắn hạn theo target-stoploss, stoploss chuẩn là{" "}
                <span className="font-semibold text-white">-7%</span>; với chiến lược
                sideway, stoploss thường siết chặt hơn ở khoảng{" "}
                <span className="font-semibold text-white">-5%</span>.
              </p>
            </div>
          </div>
        </div>
      </section>

      <section className="grid grid-cols-1 gap-5 xl:grid-cols-3">
        <GuideFeatureCard
          tone="emerald"
          title="Dải nền xanh / Base zone"
          content="Dải nền xanh đánh dấu vùng tích lũy chặt, biên độ hẹp, là vùng cần theo dõi sát để chờ tín hiệu mua chất lượng. Đây là nơi cổ phiếu có thể chuẩn bị bước vào xu hướng lớn nếu breakout thành công."
        />
        <GuideFeatureCard
          tone="amber"
          title="Trailing stop"
          content="Trailing stop là ngưỡng bảo vệ lợi nhuận động. Trong chart trung hạn, đường trailing stop màu đỏ được mô tả là đường cách đỉnh giá 7% theo giá đóng cửa. Khi giá gãy ngưỡng này, ưu tiên chuyển sang phòng thủ."
        />
        <GuideFeatureCard
          tone="cyan"
          title="Màu chart follow trend"
          content="Chart màu xanh thể hiện trạng thái thuận theo xu hướng tăng: có thể mua khi có tín hiệu hoặc tiếp tục nắm giữ. Chart màu đỏ thể hiện xu hướng yếu hoặc giảm: ưu tiên bán và không mua mới."
        />
      </section>

      <section className="liquid-glass rounded-[30px] p-6 md:p-8">
        <h2 className="text-2xl font-semibold text-white">
          3. Cách đọc MA, chart và các vùng quản trị lệnh
        </h2>

        <div className="mt-5 grid grid-cols-1 gap-4 xl:grid-cols-2">
          <GuideMiniCard
            title="Hệ thống đường MA"
            content="Màu các đường MA: MA5 xanh xám, MA10 hồng nhạt, MA20 đỏ, MA50 xanh dương, MA150 tím, MA200 vàng. Đây là các mốc quan trọng để đọc xu hướng, đọc nền giá và xác định tín hiệu mua bán."
          />
          <GuideMiniCard
            title="Xu hướng đẹp là gì?"
            content="Một trạng thái đẹp thường là giá nằm trên MA50, MA50 nằm trên MA150 hoặc MA200, nền giá đủ chặt và có lực xác nhận khi breakout. Đây là điều kiện quan trọng để tăng xác suất thành công của tín hiệu mua."
          />
          <GuideMiniCard
            title="Target"
            content="Hệ thống dùng 4 mức target: Target 1 = +10%, Target 2 = +15%, Target 3 = +25%, Target 4 = +40%, tính từ điểm mua đầu tiên. Target 1–2 phù hợp giao dịch ngắn hạn hoặc phục hồi; Target 3–4 phù hợp sóng tăng mạnh hơn."
          />
          <GuideMiniCard
            title="Cách dùng target đúng"
            content="Target không phải lúc nào cũng là điểm chốt cứng duy nhất. Nên kết hợp target với tín hiệu bán, trailing stop và trạng thái xu hướng để quyết định chốt một phần hay tiếp tục nắm giữ."
          />
        </div>
      </section>

      <section className="liquid-glass rounded-[30px] p-6 md:p-8">
        <h2 className="text-2xl font-semibold text-white">
          4. Sheet sideway và tín hiệu bắt đáy / lướt sóng
        </h2>
        <p className="mt-3 text-base leading-8 text-slate-300">
          Chart giao dịch sideway là dạng tín hiệu nhạy hơn, dùng cho cổ phiếu đi ngang,
          mua ở hỗ trợ và bán ở kháng cự. Đây là chế độ phù hợp cho giao dịch ngắn hạn,
          target thấp và cần stoploss chặt hơn so với giao dịch theo xu hướng.
        </p>

        <div className="mt-5 grid grid-cols-1 gap-4 xl:grid-cols-2">
          <GuideMiniCard
            title="Spring / điểm mua vàng trong sideway"
            content="Điểm mua số 1 màu vàng (Spring) là điểm mua bắt đáy với tỷ trọng thăm dò, sau đó có thể gia tăng thêm nếu xuất hiện tín hiệu xác nhận kế tiếp như MA Test. Đây là nhóm tín hiệu cần đọc rất kỹ bối cảnh vì tính chất ngắn hạn cao hơn."
          />
          <GuideMiniCard
            title="Khi nào nên ưu tiên sideway?"
            content="Khi cổ phiếu vận động trong biên độ hẹp, MA20 hoặc MA50 đi ngang, tín hiệu mua bán ngắn hạn có thể xuất hiện liên tục và gây nhiễu. Trong trường hợp đó, nên giao dịch với tỷ trọng vừa phải và quản trị rủi ro chặt chẽ hơn."
          />
        </div>
      </section>

      <section className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <section className="liquid-glass rounded-[28px] p-6">
          <h2 className="text-xl font-semibold text-white">5. Cách dùng Watchlist</h2>
          <p className="mt-3 text-sm leading-7 text-slate-300 md:text-base">
            Watchlist dùng để theo dõi các mã bạn thật sự quan tâm. Đây là nơi phù hợp để:
          </p>
          <div className="mt-4 space-y-3">
            <RuleItem text="Theo dõi nhanh số lượng mã đang ở trạng thái BUY, HOLD, SELL." />
            <RuleItem text="Quan sát giá hiện tại, % thay đổi, khuyến nghị, target, stoploss và entry của từng mã." />
            <RuleItem text="Rút gọn danh sách ưu tiên để không bị nhiễu bởi quá nhiều cổ phiếu cùng lúc." />
          </div>
        </section>

        <section className="liquid-glass rounded-[28px] p-6">
          <h2 className="text-xl font-semibold text-white">6. Cách dùng Screener</h2>
          <p className="mt-3 text-sm leading-7 text-slate-300 md:text-base">
            Screener là công cụ để quét toàn thị trường theo mode, timeframe, tín hiệu
            và các điều kiện kỹ thuật.
          </p>
          <div className="mt-4 space-y-3">
            <RuleItem text="Bước 1: Lọc ra nhóm mã đáng chú ý theo tín hiệu gần nhất." />
            <RuleItem text="Bước 2: Thu hẹp theo mode (ngắn hạn / trung hạn) và timeframe (D / W / M)." />
            <RuleItem text="Bước 3: Mở từng mã để xem chart, narrative và vùng quản trị lệnh trước khi hành động." />
          </div>
        </section>
      </section>

      <section className="liquid-glass rounded-[30px] p-6 md:p-8">
        <h2 className="text-2xl font-semibold text-white">
          7. Checklist điểm mua chất lượng
        </h2>
        <p className="mt-3 text-base leading-8 text-slate-300">
          Càng nhiều tiêu chí được đáp ứng thì xác suất điểm mua càng tốt. Trọng tâm
          nằm ở xu hướng, nền giá, thanh khoản, mô hình, sức mạnh so với thị trường và
          sức mạnh dòng ngành.
        </p>

        <div className="mt-5 grid grid-cols-1 gap-3 xl:grid-cols-2">
          <ChecklistItem text="Giá nằm trên MA50 và MA50 nằm trên MA150 hoặc MA200." />
          <ChecklistItem text="Nền giá tích lũy chặt, biên độ hẹp, có dải nền xanh." />
          <ChecklistItem text="Khối lượng thấp khi tích lũy và tăng mạnh khi breakout." />
          <ChecklistItem text="Có mô hình đáng tin cậy như nền phẳng, nền chồng nền, VCP, cốc tay cầm, Wyckoff..." />
          <ChecklistItem text="Cổ phiếu khỏe hơn thị trường chung và là mã mạnh trong dòng ngành." />
          <ChecklistItem text="Thị trường chung hoặc sóng ngành đang ủng hộ." />
          <ChecklistItem text="Tín hiệu mua xuất hiện đồng thuận ở nhiều chart hoặc nhiều điều kiện cùng lúc." />
          <ChecklistItem text="Không mua đuổi nếu giá đã đi quá xa so với vùng mua an toàn." />
        </div>
      </section>

      <section className="liquid-glass rounded-[30px] p-6 md:p-8">
        <h2 className="text-2xl font-semibold text-white">
          8. Nguyên tắc sử dụng hệ thống hiệu quả
        </h2>
        <div className="mt-5 space-y-3">
          <RuleItem text="Không dùng tín hiệu đơn lẻ mà bỏ qua nền giá, thanh khoản, xu hướng và bối cảnh ngành hoặc thị trường." />
          <RuleItem text="Ưu tiên kỷ luật stoploss và trailing stop trước khi nghĩ tới lợi nhuận." />
          <RuleItem text="Có thể chia vốn thành phần giao dịch trung hạn và phần giao dịch ngắn hạn để linh hoạt hơn." />
          <RuleItem text="Khi đã mua đúng và cổ phiếu vào sóng mạnh, hãy ưu tiên nắm giữ theo tín hiệu hơn là chốt quá sớm." />
          <RuleItem text="Khi cổ phiếu còn lình xình quanh điểm mua nhưng chưa vi phạm stoploss, kiên nhẫn thường hiệu quả hơn việc xử lý quá sớm." />
          <RuleItem text="Dùng Dashboard để nhìn nhanh tổng thể, Watchlist để bám sát danh sách ưu tiên, Screener để tìm cơ hội mới, và Stock Detail để ra quyết định cuối cùng." />
        </div>
      </section>

      <section className="rounded-[30px] border border-emerald-400/15 bg-emerald-500/8 p-6 md:p-8">
        <div className="flex items-start gap-3">
          <CheckCircle2 className="mt-0.5 h-6 w-6 text-emerald-300" />
          <div>
            <h2 className="text-2xl font-semibold text-white">
              Thông điệp quan trọng nhất
            </h2>
            <p className="mt-3 max-w-4xl text-base leading-8 text-emerald-100/90">
              Hệ thống này hiệu quả nhất khi bạn{" "}
              <span className="font-semibold text-white">đọc tín hiệu theo bối cảnh</span>,
              <span className="font-semibold text-white"> vào đúng tỷ trọng</span>,
              <span className="font-semibold text-white"> giữ đúng xu hướng</span> và
              <span className="font-semibold text-white"> bán đúng kỷ luật</span>.
              Mua đúng chỉ là một nửa thành công; nửa còn lại nằm ở việc nắm giữ và
              bán đúng lúc.
            </p>
          </div>
        </div>
      </section>
    </PageShell>
  );
}

function SummaryCard({
  title,
  content,
  tone,
  icon: Icon,
}: {
  title: string;
  content: string;
  tone: "emerald" | "cyan" | "rose";
  icon: LucideIcon;
}) {
  const toneClass =
    tone === "emerald"
      ? "bg-emerald-400/10 text-emerald-300 border-emerald-400/15"
      : tone === "cyan"
        ? "bg-cyan-400/10 text-cyan-300 border-cyan-400/15"
        : "bg-rose-400/10 text-rose-300 border-rose-400/15";

  return (
    <section className={`rounded-[28px] border p-6 ${toneClass}`}>
      <div className="flex items-center gap-3">
        <div className="rounded-full bg-white/10 p-2">
          <Icon className="h-5 w-5" />
        </div>
        <h2 className="text-xl font-semibold text-white">{title}</h2>
      </div>
      <p className="mt-3 text-sm leading-7 text-slate-200 md:text-base">{content}</p>
    </section>
  );
}

function SignalCard({
  badge,
  badgeClass,
  title,
  description,
  action,
  note,
  icon: Icon,
  iconClass,
}: {
  badge: string;
  badgeClass: string;
  title: string;
  description: string;
  action: string;
  note: string;
  icon: LucideIcon;
  iconClass: string;
}) {
  return (
    <div className="rounded-[24px] bg-white/[0.05] p-5">
      <div className="flex flex-wrap items-center gap-3">
        <span className={`rounded-full px-3 py-1 text-xs font-semibold ${badgeClass}`}>
          {badge}
        </span>
        <div className="rounded-full bg-white/[0.06] p-2">
          <Icon className={`h-4 w-4 ${iconClass}`} />
        </div>
      </div>

      <div className="mt-4 text-lg font-semibold text-white">{title}</div>
      <p className="mt-2 text-sm leading-7 text-slate-300">{description}</p>

      <div className="mt-4 rounded-[18px] bg-white/[0.04] p-4">
        <div className="text-xs font-medium uppercase tracking-[0.16em] text-slate-400">
          Cách hiểu nhanh
        </div>
        <div className="mt-2 text-sm leading-7 text-slate-200">{action}</div>
      </div>

      <div className="mt-3 text-xs leading-6 text-slate-400">{note}</div>
    </div>
  );
}

function GuideFeatureCard({
  title,
  content,
  tone,
}: {
  title: string;
  content: string;
  tone: "emerald" | "amber" | "cyan";
}) {
  const classes =
    tone === "emerald"
      ? "border-emerald-400/15 bg-emerald-500/8"
      : tone === "amber"
        ? "border-amber-400/15 bg-amber-500/8"
        : "border-cyan-400/15 bg-cyan-500/8";

  return (
    <section className={`rounded-[28px] border p-6 ${classes}`}>
      <h2 className="text-xl font-semibold text-white">{title}</h2>
      <p className="mt-3 text-sm leading-7 text-slate-200 md:text-base">{content}</p>
    </section>
  );
}

function GuideMiniCard({
  title,
  content,
}: {
  title: string;
  content: string;
}) {
  return (
    <div className="rounded-[22px] bg-white/[0.05] p-5">
      <div className="text-base font-semibold text-white">{title}</div>
      <div className="mt-2 text-sm leading-7 text-slate-400">{content}</div>
    </div>
  );
}

function ChecklistItem({ text }: { text: string }) {
  return (
    <div className="flex items-start gap-3 rounded-[20px] bg-white/[0.05] px-4 py-4 text-sm leading-7 text-slate-300">
      <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-300" />
      <span>{text}</span>
    </div>
  );
}

function RuleItem({ text }: { text: string }) {
  return (
    <div className="rounded-[20px] bg-white/[0.05] px-4 py-4 text-sm leading-7 text-slate-300">
      {text}
    </div>
  );
}