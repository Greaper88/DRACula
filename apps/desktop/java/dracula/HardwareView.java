// Copyright 2026 DRACula contributors
// SPDX-License-Identifier: Apache-2.0
package dracula;

import java.awt.*;
import java.awt.event.HierarchyEvent;
import java.util.Arrays;
import java.util.List;
import java.util.TreeSet;
import java.util.regex.Pattern;
import javax.swing.*;
import javax.swing.table.DefaultTableCellRenderer;
import javax.swing.table.DefaultTableModel;
import javax.swing.table.TableRowSorter;

/** Read-only, connection-local IPMI sensor view. Filtering never requests a sample. */
final class HardwareView extends JPanel {
    static final String ALL="All groups";
    final JComboBox<String> group=new JComboBox<>(new String[]{ALL});
    final JCheckBox alerts=new JCheckBox("Alerts only");
    final JCheckBox autoRefresh=new JCheckBox("Auto-refresh every 60 seconds");
    private Runnable requestRefresh=()->{};
    final Timer refreshTimer=new Timer(60_000,e->{
        if(refreshActive())requestRefresh.run();
    });
    final JLabel summary=new JLabel();
    final JTextArea details=new JTextArea("Select a sensor to see its thresholds.",2,1);
    final TableRowSorter<DefaultTableModel> sorter;
    private final JTable table;
    private String search="";

    void onRefresh(Runnable action){
        requestRefresh=action;
        autoRefresh.addItemListener(e->scheduleRefresh());
        addHierarchyListener(e->{
            if((e.getChangeFlags()&HierarchyEvent.SHOWING_CHANGED)!=0)scheduleRefresh();
        });
    }

    private boolean refreshActive(){
        Window window=SwingUtilities.getWindowAncestor(this);
        boolean minimized=window instanceof Frame frame&&(frame.getExtendedState()&Frame.ICONIFIED)!=0;
        return autoRefresh.isSelected()&&isShowing()&&!minimized;
    }

    void scheduleRefresh(){
        if(refreshActive())refreshTimer.restart();
        else refreshTimer.stop();
    }

    record Status(String level,String label) {
        public String toString(){return label;}
        boolean alert(){return level.equals("critical")||level.equals("warning");}
    }
    record Trend(double[] values,String unit) {
        public String toString(){
            if(values.length==0)return "—";
            if(values.length==1)return "1 sample";
            var stats=Arrays.stream(values).summaryStatistics();
            return values.length+" samples · Min "+stats.getMin()+" · Max "+stats.getMax()+" "+unit;
        }
    }

    HardwareView(JTable table,TableRowSorter<DefaultTableModel> sorter){
        super(new BorderLayout(0,8));
        this.sorter=sorter;
        this.table=table;
        setOpaque(false);
        var bar=new JPanel(new BorderLayout(10,0));
        bar.setOpaque(false);
        var filters=new JPanel(new FlowLayout(FlowLayout.RIGHT,8,0));
        filters.setOpaque(false);
        group.getAccessibleContext().setAccessibleName("Sensor group");
        filters.add(group);filters.add(alerts);
        bar.add(summary,BorderLayout.CENTER);bar.add(filters,BorderLayout.EAST);
        add(bar,BorderLayout.NORTH);
        details.setEditable(false);
        details.setLineWrap(true);details.setWrapStyleWord(true);
        details.setOpaque(false);
        details.setFont(summary.getFont());
        details.setBorder(BorderFactory.createEmptyBorder());
        DesktopTheme.style(details,"muted");add(details,BorderLayout.SOUTH);
        group.addActionListener(e->filter(search));
        alerts.addActionListener(e->filter(search));

        var model=sorter.getModel();
        model.setColumnIdentifiers(new String[]{"Sensor","Group","Reading","BMC status","Trend","Thresholds"});
        int[] widths={190,120,150,190,115,215};
        for(int i=0;i<widths.length;i++){
            var column=table.getColumnModel().getColumn(i);
            column.setPreferredWidth(widths[i]);
            column.setMinWidth(i==3?160:85);
        }
        table.getColumnModel().getColumn(3).setCellRenderer(new SensorRenderer());
        table.getColumnModel().getColumn(4).setCellRenderer(new SensorRenderer());
        table.setSelectionMode(ListSelectionModel.SINGLE_SELECTION);
        table.getSelectionModel().addListSelectionListener(e->{
            int row=table.getSelectedRow();
            String text="Select a sensor to see its thresholds.";
            if(row>=0 && row<table.getRowCount()){
                String limits=table.getValueAt(row,5).toString();
                text=table.getValueAt(row,0)+"  ·  "+(limits.isBlank()?"No thresholds reported":limits);
            }
            details.setText(text);
            details.setCaretPosition(0);
            details.setToolTipText(text);
        });
    }

    void load(List<Manager.Record> records){
        var model=sorter.getModel();
        int selected=table.getSelectedRow();
        Object previousSensor=selected<0?null:table.getValueAt(selected,0);
        model.setRowCount(0);
        var groups=new TreeSet<String>();
        int critical=0,warning=0,ok=0,missing=0,unknown=0;
        for(var record:records){
            var fields=record.fields();
            if(!record.kind().equals("SENSOR")||fields.length!=9)continue;
            groups.add(fields[1]);
            var status=new Status(fields[3],fields[4]);
            switch(status.level()){
                case "critical" -> critical++;
                case "warning" -> warning++;
                case "ok" -> ok++;
                case "unavailable" -> missing++;
                default -> unknown++;
            }
            double[] samples=fields[6].isEmpty()?new double[0]:
                Arrays.stream(fields[6].split(",")).mapToDouble(Double::parseDouble).toArray();
            model.addRow(new Object[]{fields[0],fields[1],fields[2],status,new Trend(samples,fields[8]),fields[5]});
        }
        summary.setText(critical+" critical   ·   "+warning+" warning   ·   "+ok+" OK   ·   "+missing+" unavailable"
            +(unknown>0?"   ·   "+unknown+" other":""));
        DesktopTheme.style(summary,critical>0?"danger":warning>0?"warning":"muted");
        String previous=(String)group.getSelectedItem();
        group.removeAllItems();group.addItem(ALL);groups.forEach(group::addItem);
        if(previous!=null&&groups.contains(previous))group.setSelectedItem(previous);
        filter(search);
        if(previousSensor!=null){
            for(int i=0;i<table.getRowCount();i++)if(previousSensor.equals(table.getValueAt(i,0))){
                table.setRowSelectionInterval(i,i);
                break;
            }
        }
    }

    void filter(String term){
        search=term;
        String selected=(String)group.getSelectedItem();
        var pattern=Pattern.compile(Pattern.quote(term),Pattern.CASE_INSENSITIVE|Pattern.UNICODE_CASE);
        sorter.setRowFilter(new RowFilter<>(){
            public boolean include(Entry<? extends DefaultTableModel,? extends Integer> row){
                if(selected!=null&&!ALL.equals(selected)&&!selected.equals(row.getStringValue(1)))return false;
                if(alerts.isSelected()&&!((Status)row.getValue(3)).alert())return false;
                for(int i=0;i<row.getValueCount();i++)if(pattern.matcher(row.getStringValue(i)).find())return true;
                return false;
            }
        });
    }

    static final class SensorRenderer extends DefaultTableCellRenderer {
        private double[] samples;
        public Component getTableCellRendererComponent(JTable table,Object value,boolean selected,boolean focus,int row,int column){
            putClientProperty("html.disable",Boolean.TRUE);
            super.getTableCellRendererComponent(table,value,selected,focus,row,column);
            setBorder(BorderFactory.createEmptyBorder(0,7,0,7));
            setBackground(selected?DesktopTheme.selected():DesktopTheme.row(row,false));
            setForeground(DesktopTheme.muted());setToolTipText(value.toString());
            if(value instanceof Status status)setForeground(switch(status.level()){
                case "critical" -> DesktopTheme.danger();
                case "warning" -> DesktopTheme.warning();
                case "ok" -> DesktopTheme.success();
                default -> DesktopTheme.muted();
            });
            samples=value instanceof Trend trend&&trend.values().length>1?trend.values():null;
            if(samples!=null)setText("");
            getAccessibleContext().setAccessibleName(value.toString());
            return this;
        }
        protected void paintComponent(Graphics graphics){
            super.paintComponent(graphics);
            if(samples==null)return;
            var g=(Graphics2D)graphics.create();
            try{
                g.setRenderingHint(RenderingHints.KEY_ANTIALIASING,RenderingHints.VALUE_ANTIALIAS_ON);
                g.setStroke(new BasicStroke(2));g.setColor(DesktopTheme.accent());
                var stats=Arrays.stream(samples).summaryStatistics();
                double span=stats.getMax()-stats.getMin();
                var line=new java.awt.geom.Path2D.Double();
                for(int i=0;i<samples.length;i++){
                    double x=8.0+(getWidth()-16.0)*i/(samples.length-1);
                    double y=span==0?getHeight()/2.0:6+(getHeight()-12)*(stats.getMax()-samples[i])/span;
                    if(i==0)line.moveTo(x,y);else line.lineTo(x,y);
                }
                g.draw(line);
            }finally{g.dispose();}
        }
    }
}
